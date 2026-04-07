#include "Dkinematics.h"
#include "motion.h"  // Include the motion class for interpolation functions
#include <SCServo.h>  // Include the SCServo library for serial-based servo control
#include <ESP32Servo.h>  // Include the ESP32Servo library
#include <algorithm> 
#include <FastAccelStepper.h>  // FastAccelStepper library for velocity-mode conveyor control

SMS_STS st; // For 4-4 motors
SMS_STS st_gripper; // For 3-3 motors
Servo solenoidValve;  // Servo object to control the solenoid valve
Servo motor;          // Servo object to control the motor

// Define the UART pins and baud rate for servo communication
#define S_RXD 16 // red board
#define S_TXD 17
#define S_RXD_G 18
#define S_TXD_G 19
#define STEP_PIN 14
#define DIR_PIN 13
#define ENABLE_PIN -1  // Set to valid GPIO if you have enable pin, else -1

// Gripper servo configuration (ST servo on serial bus)
#define GRIPPER_MOTOR_ID 7
#define ORIENT_MOTOR_ID 4

const float J4_MIN_ANGLE = -90.0f;
const float J4_MAX_ANGLE = 90.0f;

const float GRIPPER_OPEN_ANGLE = -65.0f;   // Open position
const float GRIPPER_CLOSE_ANGLE = -5.0f;   // Close/Grip position
const int GRIPPER_SPEED = 3073;            // Speed value for gripper
const int GRIPPER_ACC = 150;               // Acceleration for gripper

// Define the servo position range for ST servos
const int ST_MIN_POSITION = 0;
const int ST_MAX_POSITION = 4095;

// FastAccelStepper objects
FastAccelStepperEngine engine;
FastAccelStepper* stepper = nullptr;

const int ORIENT_SPEED = 3073;
const int ORIENT_ACC = 150;

// Calculate the bits per degree based on the defined range for ST servos
const float MIN_ANGLE = -165.0f;
const float MAX_ANGLE = 165.0f;
const float ST_SERVO_RESOLUTION = (ST_MAX_POSITION - ST_MIN_POSITION) / (MAX_ANGLE - MIN_ANGLE);

// Define the angle range for each joint
const float j_1_min = -50.0f;
const float j_1_max = 50.0f;
const float j_2_min = -50.0f;
const float j_2_max = 50.0f;
const float j_3_min = -50.0f;
const float j_3_max = 50.0f;

// Define home positions for each motor (in degrees)
const float HOME_POSITIONS[3] = {0.0f, 0.0f, 0.0f};

// Define the maximum buffer size
const int MAX_BUFFER_SIZE = 2000;
const int MAX_INTERPOLATION_POINTS = 50; // Maximum number of interpolation points
float positionBuffer[MAX_BUFFER_SIZE][3]; // Buffer to store joint angles
Point interpolationPoints[MAX_INTERPOLATION_POINTS]; // Buffer to store multiple interpolation points
bool gripperStateAtPoint[MAX_INTERPOLATION_POINTS]; // Gripper state for each interpolation point (true = grip, false = release)
bool gripperBuffer[MAX_BUFFER_SIZE];       // Buffer to store gripper states (true = suck, false = release)
int bufferIndex = 0;                      // Current index in the buffer
bool interpolationMode = false;           // Flag to check if we are in interpolation mode
int interpolationIndex = 0;               // Index to track interpolation points

// Interpolation mode selection: 1 = Interpolation, 2 = P2P (Point-to-Point)
enum InterpolationModeType { MODE_INTERPOLATION = 1, MODE_P2P = 2 };
InterpolationModeType selectedInterpolationMode = MODE_INTERPOLATION; // Default to interpolation mode

// Variables to store the last calculated angles (before saving)
float lastTheta1, lastTheta2, lastTheta3;
bool lastGripperState = false;  // Last gripper state (false = release, true = suck)

// Motor speed for interpolation/P2P movements (0-3073, default 1500)
uint16_t motorSpeed = 1500;  // Default speed value

// Variables for loop run control
bool loopRunActive = false;
bool movingForward = true;        // Direction of interpolation (forward or backward through points)
int currentSegment = 0;           // Current segment index being interpolated
bool segmentInProgress = false;   // True if currently executing a segment
int targetCycleCount = 0;         // Target number of cycles to run (0 = infinite)
int completedCycles = 0;          // Number of cycles completed
unsigned long loopStartTime = 0;  // Start time for the entire loop sequence

// Variables for P2P CPM (Cycles Per Minute) tracking
unsigned long p2pCycleStartTime = 0;  // Start time of current P2P cycle
unsigned long p2pCycleEndTime = 0;    // End time of completed P2P cycle
unsigned long p2pLoopCycleStartTime = 0;  // Start time for loop P2P cycle

// Conveyor control with FastAccelStepper - velocity mode
const uint32_t DEFAULT_SPEED_HZ = 1000;   // steps/s
const uint32_t DEFAULT_ACCEL_HZ2 = 2000;  // steps/s^2

// Desired (target) parameters
volatile uint32_t target_speed_hz = DEFAULT_SPEED_HZ;
volatile uint32_t target_accel_hz2 = DEFAULT_ACCEL_HZ2;
volatile bool desired_forward = true;  // true=Forward, false=Backward

// Internal state machine for conveyor
enum class ConvState { IDLE, ACCEL_OR_RUN, DECEL_TO_STOP, PENDING_DIRECTION_CHANGE };
ConvState conv_state = ConvState::IDLE;

// Map angle to servo position for ST servos
int angleToSTPosition(float angle) {
    return round(((angle - MIN_ANGLE) * ST_SERVO_RESOLUTION) + ST_MIN_POSITION);
}

// Clamp a value to a specified range
template <typename T>
T clamp(T value, T min, T max) {
    return (value < min) ? min : (value > max) ? max : value;
}

// Helper: begin motion in current desired direction at target speed/accel
void start_motion_if_ready() {
    if (!stepper) return;

    stepper->setAcceleration(target_accel_hz2);
    stepper->setSpeedInHz(target_speed_hz);

    if (desired_forward) {
        stepper->runForward();
    } else {
        stepper->runBackward();
    }
    conv_state = ConvState::ACCEL_OR_RUN;
}

// Request a smooth stop (decelerate to zero)
void request_smooth_stop() {
    if (!stepper) return;
    stepper->stopMove(); // decelerates using current acceleration
    conv_state = ConvState::DECEL_TO_STOP;
}

// Change direction smoothly: decel → flip → accel
void smooth_change_direction() {
    // If we're already stopped, just start in the opposite direction
    if (!stepper || !stepper->isRunning()) {
        desired_forward = !desired_forward;
        start_motion_if_ready();
        return;
    }
    // Else queue the change: decel to stop, then flip in loop()
    desired_forward = !desired_forward;
    request_smooth_stop();
    conv_state = ConvState::PENDING_DIRECTION_CHANGE;
}

// Print conveyor status
void print_conveyor_status() {
    Serial.println(F("=== Conveyor Status ==="));
    Serial.print(F("State: "));
    switch (conv_state) {
        case ConvState::IDLE: Serial.println(F("IDLE")); break;
        case ConvState::ACCEL_OR_RUN: Serial.println(F("RUN")); break;
        case ConvState::DECEL_TO_STOP: Serial.println(F("DECEL_TO_STOP")); break;
        case ConvState::PENDING_DIRECTION_CHANGE: Serial.println(F("PENDING_DIRECTION_CHANGE")); break;
    }
    Serial.print(F("Desired Dir: ")); Serial.println(desired_forward ? F("Forward") : F("Backward"));
    Serial.print(F("Target Speed (steps/s): ")); Serial.println(target_speed_hz);
    Serial.print(F("Target Accel (steps/s^2): ")); Serial.println(target_accel_hz2);
    Serial.print(F("Is Running: ")); Serial.println(stepper && stepper->isRunning() ? F("Yes") : F("No"));
    Serial.println(F("======================="));
}

// Print interpolation status
void print_interpolation_status() {
    Serial.println(F("=== Interpolation Status ==="));
    Serial.print(F("Loop Active: ")); Serial.println(loopRunActive ? F("Yes") : F("No"));
    if (loopRunActive) {
        Serial.print(F("Current Segment: ")); Serial.print(currentSegment + 1);
        Serial.print(F(" / ")); Serial.println(interpolationIndex);
        Serial.print(F("In Progress: ")); Serial.println(segmentInProgress ? F("Yes") : F("No"));
    }
    Serial.print(F("Total Points: ")); Serial.println(interpolationIndex);
    Serial.println(F("============================"));
}

// Print system status (both conveyor and interpolation)
void print_system_status() {
    Serial.println(F("\n========== SYSTEM STATUS =========="));
    
    Serial.println(F("\n--- Conveyor ---"));
    Serial.print(F("State: "));
    switch (conv_state) {
        case ConvState::IDLE: Serial.println(F("IDLE")); break;
        case ConvState::ACCEL_OR_RUN: Serial.println(F("RUNNING")); break;
        case ConvState::DECEL_TO_STOP: Serial.println(F("STOPPING")); break;
        case ConvState::PENDING_DIRECTION_CHANGE: Serial.println(F("CHANGING DIR")); break;
    }
    Serial.print(F("Running: ")); Serial.println(stepper && stepper->isRunning() ? F("Yes") : F("No"));
    Serial.print(F("Direction: ")); Serial.println(desired_forward ? F("Forward") : F("Backward"));
    Serial.print(F("Speed: ")); Serial.print(target_speed_hz); Serial.println(F(" steps/s"));
    
    Serial.println(F("\n--- Interpolation Loop ---"));
    Serial.print(F("Active: ")); Serial.println(loopRunActive ? F("Yes") : F("No"));
    if (loopRunActive) {
        Serial.print(F("Segment: ")); Serial.print(currentSegment + 1);
        Serial.print(F(" / ")); Serial.println(interpolationIndex);
    }
    Serial.print(F("Total Points: ")); Serial.println(interpolationIndex);
    
    Serial.println(F("\n===================================\n"));
    Serial.println(F("💡 TIP: Both can run simultaneously!"));
}

void setup() {
    // Serial.begin(115200);
    // delay(50);
    // Serial.println("Delta Robot Control System - FastAccelStepper Mode");
    
    // Serial1.begin(1000000, SERIAL_8N1, S_RXD, S_TXD); //   C1
    Serial.begin(921600);
    delay(50);
    Serial.println("Delta Robot Control System - FastAccelStepper Mode");

    Serial1.begin(115200, SERIAL_8N1, S_RXD, S_TXD);
    st.pSerial = &Serial1; 
    
    Serial2.begin(1000000, SERIAL_8N1, S_RXD_G, S_TXD_G);
    st_gripper.pSerial = &Serial2;
    
    Dkinematics.init();
    Motion.init();  //  Initialize the motion system

    solenoidValve.attach(15); // Attach the solenoid valve to pin 15
    motor.attach(4);        // Attach the motor to pin 4
    solenoidValve.write(0);  // Initialize the solenoid valve to the closed position
    motor.write(0);          // Initialize the motor to the off position
    pinMode(33, OUTPUT);
    
    // Initialize FastAccelStepper engine and stepper
    engine.init();
    stepper = engine.stepperConnectToPin(STEP_PIN);
    if (!stepper) {
        Serial.println(F("ERROR: stepperConnectToPin failed. Check STEP_PIN wiring."));
    } else {
        stepper->setDirectionPin(DIR_PIN, true /* dirHighCountsUp */);
        if (ENABLE_PIN >= 0) {
            stepper->setEnablePin(ENABLE_PIN);
            stepper->setAutoEnable(true); // auto-enable on motion
        }
        
        // Set safe defaults
        stepper->setAcceleration(DEFAULT_ACCEL_HZ2);
        stepper->setSpeedInHz(DEFAULT_SPEED_HZ);
        
        conv_state = ConvState::IDLE;
        Serial.println(F("FastAccelStepper initialized successfully."));
    }
    
    // Move to initial home positions
    moveToHomePositions();
    
    Serial.println("Ready to receive commands...");
}

void moveToHomePositions() {
    moveServosSynchronized(HOME_POSITIONS[0], HOME_POSITIONS[1], HOME_POSITIONS[2]);
    solenoidValve.write(0);  // Release the gripper
    motor.write(0);          // Turn off the motor
    delay(1000);
}

// Function to move all servos synchronously
void moveServosSynchronized(float theta1, float theta2, float theta3) {
    Serial.println("Sending servo commands...");
    Serial.print("Theta1: "); Serial.println(theta1);
    Serial.print("Theta2: "); Serial.println(theta2);
    Serial.print("Theta3: "); Serial.println(theta3);

    // Convert angles to positions
    int targetPosition1 = angleToSTPosition(std::clamp(theta1, j_1_min, j_1_max));
    int targetPosition2 = angleToSTPosition(std::clamp(theta2, j_2_min, j_2_max));
    int targetPosition3 = angleToSTPosition(std::clamp(theta3, j_3_min, j_3_max));

    Serial.print("TargetPosition1: "); Serial.println(targetPosition1);
    Serial.print("TargetPosition2: "); Serial.println(targetPosition2);
    Serial.print("TargetPosition3: "); Serial.println(targetPosition3);

    u8 ID[3] = {1, 2, 3}; // Servo IDs
    s16 Position[3] = {targetPosition1, targetPosition2, targetPosition3};
    u16 Speed[3] = {motorSpeed, motorSpeed, motorSpeed};  // Use the configured motor speed
    u8 ACC[3] = {100, 100, 100};        // Set acceleration for each servo

    // Send commands to all servos at once
    st.SyncWritePosEx(ID, 3, Position, Speed, ACC);
}

// Control gripper using ST servo (Motor ID 7)
void controlGripper(bool grip) {
    if (grip) {
        // Close/Grip position
        Serial.println("Gripper: Closing/Gripping...");
        st_gripper.WritePosEx(GRIPPER_MOTOR_ID, angleToSTPosition(GRIPPER_CLOSE_ANGLE), GRIPPER_SPEED, GRIPPER_ACC);
        // Delay removed for faster operation
        Serial.println("Gripper: Closed");
    } else {
        // Open/Release position
        Serial.println("Gripper: Opening/Releasing...");
        st_gripper.WritePosEx(GRIPPER_MOTOR_ID, angleToSTPosition(GRIPPER_OPEN_ANGLE), GRIPPER_SPEED, GRIPPER_ACC);
        // Delay removed for faster operation
        Serial.println("Gripper: Open");
    }
}

// Legacy vacuum gripper control (for backward compatibility)
void controlVacuumGripper(bool suck) {
    if (suck) {
        digitalWrite(33, HIGH);
        solenoidValve.write(0);
        motor.write(180);   
        Serial.println("Vacuum: Sucking");
    } else {
        digitalWrite(33, LOW);
        solenoidValve.write(180);
        motor.write(0);    
        Serial.println("Vacuum: Released");
    }
}

// Save current interpolation point to buffer with gripper state
void saveInterpolationPoint(Point point, bool gripperState) {
    if (interpolationIndex < MAX_INTERPOLATION_POINTS) {
        interpolationPoints[interpolationIndex] = point;
        gripperStateAtPoint[interpolationIndex] = gripperState;
        interpolationIndex++;
        Serial.print("Interpolation point ");
        Serial.print(interpolationIndex);
        Serial.print(" saved: X = ");
        Serial.print(point.X);
        Serial.print(", Y = ");
        Serial.print(point.Y);
        Serial.print(", Z = ");
        Serial.print(point.Z);
        Serial.print(", Gripper = ");
        Serial.println(gripperState ? "GRIP" : "RELEASE");
    } else {
        Serial.println("Interpolation buffer full. Maximum points reached.");
    }
}

// P2P mode: Execute IK for each point directly without interpolation
void runP2P() {
    if (interpolationIndex >= 1) {
        Serial.println("Running P2P mode - executing IK for each saved point...");
        Serial.print("Total points: ");
        Serial.println(interpolationIndex);
        
        // Record start time for CPM calculation
        p2pCycleStartTime = millis();
        
        for (int i = 0; i < interpolationIndex; i++) {
            Serial.print("Moving to Point ");
            Serial.print(i + 1);
            Serial.print(": X = ");
            Serial.print(interpolationPoints[i].X);
            Serial.print(", Y = ");
            Serial.print(interpolationPoints[i].Y);
            Serial.print(", Z = ");
            Serial.println(interpolationPoints[i].Z);
            
            // Execute IK for this point
            Angle angleposition;
            if (Dkinematics.InverseKinematicsCalculations(interpolationPoints[i], angleposition)) {
                Serial.print("  IK Result -> Theta1: ");
                Serial.print(angleposition.Theta1);
                Serial.print(", Theta2: ");
                Serial.print(angleposition.Theta2);
                Serial.print(", Theta3: ");
                Serial.println(angleposition.Theta3);
                
                moveServosSynchronized(angleposition.Theta1, angleposition.Theta2, angleposition.Theta3);
                
                // Wait for servos to reach position
                delay(300);
                
                // Execute gripper action at this point
                Serial.print("  Gripper = ");
                Serial.println(gripperStateAtPoint[i] ? "GRIP" : "RELEASE");
                controlGripper(gripperStateAtPoint[i]);
                
                delay(500);
            } else {
                Serial.print("IK Calculation failed at Point ");
                Serial.println(i + 1);
                return;
            }
        }
        
        // Calculate and display CPM
        p2pCycleEndTime = millis();
        unsigned long cycleTimeMs = p2pCycleEndTime - p2pCycleStartTime;
        float cycleTimeSeconds = cycleTimeMs / 1000.0;
        
        // CPM = (60 seconds / cycle time in seconds) * number of points
        // Since we're moving through all points, each point is one cycle
        float cpm = 0.0;
        if (cycleTimeSeconds > 0) {
            cpm = (60.0 / cycleTimeSeconds) * interpolationIndex;
        }
        
        Serial.println("P2P sequence completed successfully.");
        Serial.print("=== P2P Performance Metrics ===");
        Serial.println();
        Serial.print("Cycle Time: ");
        Serial.print(cycleTimeSeconds, 2);
        Serial.print(" seconds (");
        Serial.print(cycleTimeMs);
        Serial.println(" ms)");
        Serial.print("Points: ");
        Serial.println(interpolationIndex);
        Serial.print("CPM (Cycles Per Minute): ");
        Serial.print(cpm, 2);
        Serial.println();
        Serial.println("=================================");
        
        // Send structured CPM data for UI parsing
        Serial.print("CPM_DATA:");
        Serial.print(cpm, 2);
        Serial.print(":");
        Serial.print(cycleTimeSeconds, 2);
        Serial.print(":");
        Serial.println(interpolationIndex);
    } else {
        Serial.println("Please save at least one point for P2P mode.");
    }
}

void runInterpolation() {
    // Check which mode is selected
    if (selectedInterpolationMode == MODE_P2P) {
        runP2P();
        return;
    }
    
    // Original interpolation mode
    if (interpolationIndex >= 2) {
        // Run interpolation through all consecutive point pairs
        Serial.println("Running interpolation through all points with gripper actions...");
        Serial.print("Total points: ");
        Serial.println(interpolationIndex);
        
        // Execute gripper action at first point
        Serial.print("At Point 1: Gripper = ");
        Serial.println(gripperStateAtPoint[0] ? "GRIP" : "RELEASE");
        controlGripper(gripperStateAtPoint[0]);
        
        for (int i = 0; i < interpolationIndex - 1; i++) {
            Serial.print("Interpolating from Point ");
            Serial.print(i + 1);
            Serial.print(" to Point ");
            Serial.println(i + 2);
            
            Serial.print("  Start: X = ");
            Serial.print(interpolationPoints[i].X);
            Serial.print(", Y = ");
            Serial.print(interpolationPoints[i].Y);
            Serial.print(", Z = ");
            Serial.println(interpolationPoints[i].Z);

            Serial.print("  End: X = ");
            Serial.print(interpolationPoints[i + 1].X);
            Serial.print(", Y = ");
            Serial.print(interpolationPoints[i + 1].Y);
            Serial.print(", Z = ");
            Serial.println(interpolationPoints[i + 1].Z);

            // Assign current and desired points for interpolation
            Motion.Data.CurrentPoint = interpolationPoints[i];
            Motion.Data.DesiredPoint = interpolationPoints[i + 1];

            bool success = Motion.LinearInterpolation();
            if (!success) {
                Serial.print("Linear Interpolation failed at segment ");
                Serial.println(i + 1);
                return;
            }
            
            // Execute gripper action after reaching the point
            Serial.print("At Point ");
            Serial.print(i + 2);
            Serial.print(": Gripper = ");
            Serial.println(gripperStateAtPoint[i + 1] ? "GRIP" : "RELEASE");
            controlGripper(gripperStateAtPoint[i + 1]);
            
            delay(100); // Small delay between segments
        }
        Serial.println("Interpolation sequence completed successfully.");
    } else {
        Serial.println("Please save at least two points for interpolation.");
    }
}




// Function to run circle interpolation
void runCircleInterpolation(float i, float j, bool clockwise) {
    Serial.println("Running circle interpolation...");

    // Print inputs for verification
    Serial.print("Center Offset i: "); Serial.println(i);
    Serial.print("Center Offset j: "); Serial.println(j);
    Serial.print("Clockwise: "); Serial.println(clockwise);

    // Attempt circular interpolation
    bool success = Motion.CircleInterpolation(i, j, clockwise);  // Use circle interpolation from Motion.cpp
    
    if (success) {
        Serial.println("Circle interpolation completed successfully.");
    } else {
        Serial.println("Circle interpolation failed.");
    }
}


// Function to run Bezier curve interpolation between saved points
// Function to run Bezier curve interpolation between two control points
void runBezierInterpolation(Point p1, Point p2) {
    Serial.println("Running Bezier curve interpolation...");

    // Print control points for debugging
    Serial.print("Control Point 1: X = ");
    Serial.print(p1.X); Serial.print(", Y = ");
    Serial.print(p1.Y); Serial.print(", Z = ");
    Serial.println(p1.Z);

    Serial.print("Control Point 2: X = ");
    Serial.print(p2.X); Serial.print(", Y = ");
    Serial.print(p2.Y); Serial.print(", Z = ");
    Serial.println(p2.Z);

    // Run the Bezier curve interpolation
    bool success = Motion.Bezier4PointInterpolation(p1, p2);

    if (success) {
        Serial.println("Bezier curve interpolation completed successfully.");
    } else {
        Serial.println("Bezier curve interpolation failed.");
    }
}


// Start loop interpolation (non-blocking)
void loopRunInterpolation(int cycleCount = 0) {
    if (interpolationIndex >= 2 || (selectedInterpolationMode == MODE_P2P && interpolationIndex >= 1)) {
        loopRunActive = true;
        movingForward = true;
        currentSegment = 0;
        segmentInProgress = false;
        targetCycleCount = cycleCount;  // 0 = infinite
        completedCycles = 0;
        loopStartTime = millis();  // Record start time for overall CPM calculation
        
        if (cycleCount > 0) {
            Serial.print("Starting non-blocking loop interpolation with ");
            Serial.print(cycleCount);
            Serial.println(" cycles...");
        } else {
            Serial.println("Starting non-blocking infinite loop interpolation...");
        }
        Serial.println("Conveyor can run simultaneously!");
    } else {
        Serial.println("Please save at least two points for interpolation (or one for P2P) before running the loop.");
    }
}

// Non-blocking interpolation loop handler - called every loop iteration
void handleInterpolationLoop() {
    if (!loopRunActive) {
        return;
    }

    // If a segment is already in progress, skip (wait for it to complete)
    if (segmentInProgress) {
        return;
    }

    // P2P Mode - Execute IK for each point
    if (selectedInterpolationMode == MODE_P2P) {
        if (currentSegment < interpolationIndex) {
            // Start timing on first point of cycle (when starting a new cycle)
            if (currentSegment == 0) {
                p2pLoopCycleStartTime = millis();
            }
            
            Serial.print("Loop P2P: Moving to Point ");
            Serial.print(currentSegment + 1);
            Serial.print(" → X=");
            Serial.print(interpolationPoints[currentSegment].X);
            Serial.print(", Y=");
            Serial.print(interpolationPoints[currentSegment].Y);
            Serial.print(", Z=");
            Serial.println(interpolationPoints[currentSegment].Z);
            
            segmentInProgress = true;
            
            // Execute IK for this point
            Angle angleposition;
            if (Dkinematics.InverseKinematicsCalculations(interpolationPoints[currentSegment], angleposition)) {
                moveServosSynchronized(angleposition.Theta1, angleposition.Theta2, angleposition.Theta3);
                delay(300); // Wait for servos to reach position
                
                // Execute gripper action
                Serial.print("  Gripper = ");
                Serial.println(gripperStateAtPoint[currentSegment] ? "GRIP" : "RELEASE");
                controlGripper(gripperStateAtPoint[currentSegment]);
                
                segmentInProgress = false;
                currentSegment++;
                delay(100);
            } else {
                Serial.print("IK Calculation failed at Point ");
                Serial.println(currentSegment + 1);
                loopRunActive = false;
                segmentInProgress = false;
                return;
            }
        } else {
            // Reached end of cycle
            completedCycles++;
            
            unsigned long cycleEndTime = millis();
            unsigned long cycleTimeMs = cycleEndTime - p2pLoopCycleStartTime;
            float cycleTimeSeconds = cycleTimeMs / 1000.0;
            
            Serial.print("Loop P2P: Cycle ");
            Serial.print(completedCycles);
            if (targetCycleCount > 0) {
                Serial.print(" / ");
                Serial.print(targetCycleCount);
            }
            Serial.println(" completed.");
            
            // Check if target cycles reached
            if (targetCycleCount > 0 && completedCycles >= targetCycleCount) {
                // Calculate overall CPM for all cycles
                unsigned long totalTimeMs = cycleEndTime - loopStartTime;
                float totalTimeSeconds = totalTimeMs / 1000.0;
                
                float overallCPM = 0.0;
                if (totalTimeSeconds > 0) {
                    overallCPM = (60.0 / totalTimeSeconds) * completedCycles * interpolationIndex;
                }
                
                Serial.println("=== P2P Loop Completed ===");
                Serial.print("Total Cycles: ");
                Serial.println(completedCycles);
                Serial.print("Total Time: ");
                Serial.print(totalTimeSeconds, 2);
                Serial.print(" seconds (");
                Serial.print(totalTimeMs);
                Serial.println(" ms)");
                Serial.print("Points per Cycle: ");
                Serial.println(interpolationIndex);
                Serial.print("Overall CPM (Cycles Per Minute): ");
                Serial.print(overallCPM, 2);
                Serial.println();
                Serial.println("===========================");
                
                // Send structured CPM data for UI parsing
                Serial.print("CPM_DATA:");
                Serial.print(overallCPM, 2);
                Serial.print(":");
                Serial.print(totalTimeSeconds, 2);
                Serial.print(":");
                Serial.println(completedCycles * interpolationIndex);
                
                // Stop the loop
                loopRunActive = false;
                Serial.println("Loop stopped after completing target cycles.");
                return;
            }
            
            // Calculate and display per-cycle CPM
            float cpm = 0.0;
            if (cycleTimeSeconds > 0) {
                cpm = (60.0 / cycleTimeSeconds) * interpolationIndex;
            }
            
            Serial.print("=== P2P Loop Performance Metrics ===");
            Serial.println();
            Serial.print("Cycle Time: ");
            Serial.print(cycleTimeSeconds, 2);
            Serial.print(" seconds (");
            Serial.print(cycleTimeMs);
            Serial.println(" ms)");
            Serial.print("Points: ");
            Serial.println(interpolationIndex);
            Serial.print("CPM (Cycles Per Minute): ");
            Serial.print(cpm, 2);
            Serial.println();
            Serial.println("=====================================");
            
            // Send structured CPM data for UI parsing (per-cycle)
            Serial.print("CPM_DATA:");
            Serial.print(cpm, 2);
            Serial.print(":");
            Serial.print(cycleTimeSeconds, 2);
            Serial.print(":");
            Serial.println(interpolationIndex);
            
            // Reset for next cycle (timing will restart when currentSegment becomes 0)
            Serial.println("Loop P2P: Restarting from Point 1...");
            currentSegment = 0;
            delay(200);
        }
    } 
    // Interpolation Mode - Original behavior
    else {
        // Execute next segment
        if (currentSegment < interpolationIndex - 1) {
            Serial.print("Loop: Point ");
            Serial.print(currentSegment + 1);
            Serial.print(" → Point ");
            Serial.println(currentSegment + 2);
            
            Motion.Data.CurrentPoint = interpolationPoints[currentSegment];
            Motion.Data.DesiredPoint = interpolationPoints[currentSegment + 1];
            
            segmentInProgress = true;
            bool success = Motion.LinearInterpolation();
            segmentInProgress = false;
            
            if (!success) {
                Serial.println("Linear Interpolation failed. Stopping loop.");
                loopRunActive = false;
                return;
            }
            
            // Execute gripper action after reaching the point
            Serial.print("At Point ");
            Serial.print(currentSegment + 2);
            Serial.print(": Gripper = ");
            Serial.println(gripperStateAtPoint[currentSegment + 1] ? "GRIP" : "RELEASE");
            controlGripper(gripperStateAtPoint[currentSegment + 1]);
            
            currentSegment++;
            delay(100); // Small delay between segments
        } else {
            // Reached end, move back to Point 1 to restart
            Serial.print("Loop: Moving from Point ");
            Serial.print(interpolationIndex);
            Serial.println(" back to Point 1...");
            
            Motion.Data.CurrentPoint = interpolationPoints[interpolationIndex - 1];
            Motion.Data.DesiredPoint = interpolationPoints[0];
            
            segmentInProgress = true;
            bool success = Motion.LinearInterpolation();
            segmentInProgress = false;
            
            if (!success) {
                Serial.println("Linear Interpolation failed returning to start. Stopping loop.");
                loopRunActive = false;
                return;
            }
            
            // Execute gripper action at Point 1
            Serial.print("At Point 1: Gripper = ");
            Serial.println(gripperStateAtPoint[0] ? "GRIP" : "RELEASE");
            controlGripper(gripperStateAtPoint[0]);
            
            // Cycle completed
            completedCycles++;
            
            Serial.print("Loop Interpolation: Cycle ");
            Serial.print(completedCycles);
            if (targetCycleCount > 0) {
                Serial.print(" / ");
                Serial.print(targetCycleCount);
            }
            Serial.println(" completed.");
            
            // Check if target cycles reached
            if (targetCycleCount > 0 && completedCycles >= targetCycleCount) {
                // Calculate overall CPM for all cycles
                unsigned long totalTimeMs = millis() - loopStartTime;
                float totalTimeSeconds = totalTimeMs / 1000.0;
                
                float overallCPM = 0.0;
                if (totalTimeSeconds > 0) {
                    // For interpolation, each cycle goes through all points
                    overallCPM = (60.0 / totalTimeSeconds) * completedCycles;
                }
                
                Serial.println("=== Interpolation Loop Completed ===");
                Serial.print("Total Cycles: ");
                Serial.println(completedCycles);
                Serial.print("Total Time: ");
                Serial.print(totalTimeSeconds, 2);
                Serial.print(" seconds (");
                Serial.print(totalTimeMs);
                Serial.println(" ms)");
                Serial.print("Overall CPM (Cycles Per Minute): ");
                Serial.print(overallCPM, 2);
                Serial.println();
                Serial.println("====================================");
                
                // Send structured CPM data for UI parsing
                Serial.print("CPM_DATA:");
                Serial.print(overallCPM, 2);
                Serial.print(":");
                Serial.print(totalTimeSeconds, 2);
                Serial.print(":");
                Serial.println(completedCycles);
                
                // Stop the loop
                loopRunActive = false;
                Serial.println("Loop stopped after completing target cycles.");
                return;
            }
            
            currentSegment = 0;
            delay(200); // Small delay before restarting the sequence
        }
    }
}

void loopRunCircleInterpolation(float i, float j, bool clockwise) {
    loopRunActive = true;

    while (loopRunActive) {
        Serial.println("Looping circular interpolation...");

        // Perform the circular interpolation
        Serial.println("Performing circular interpolation...");
        if (!Motion.CircleInterpolation(i, j, clockwise)) {
            Serial.println("Circular Interpolation failed.");
            break;
        }

        // Check for stop command after completing the circle
        if (Serial.available() > 0) {
            String input = Serial.readStringUntil('\n');
            input.trim();
            if (input.startsWith("stop")) {
                loopRunActive = false;
                Serial.println("Loop run stopped.");
                break;
            }
        }

        delay(100);  // Optional: add a small delay for smoother looping
    }
}


void saveCurrentStateToBuffer(float theta1, float theta2, float theta3, bool gripperState) {
    if (bufferIndex < MAX_BUFFER_SIZE) {
        positionBuffer[bufferIndex][0] = theta1;
        positionBuffer[bufferIndex][1] = theta2;
        positionBuffer[bufferIndex][2] = theta3;
        gripperBuffer[bufferIndex] = gripperState;
        bufferIndex++;
        Serial.println("State saved to buffer.");
    } else {
        Serial.println("Buffer is full. Cannot save more states.");
    }
}

void runSavedPositions() {
    u8 ID[3] = {1, 2, 3}; // Servo IDs
    s16 Position[3];
    u16 Speed[3] = {1000, 1000, 1000}; // Speeds for each servo
    u8 ACC[3] = {100, 100, 100}; // Acceleration for each servo

    for (int i = 0; i < bufferIndex; i++) {
        // Convert angles to positions
        for (int j = 0; j < 3; j++) {
            Position[j] = angleToSTPosition(positionBuffer[i][j]);
        }

        // Send commands to all servos at once
        st.SyncWritePosEx(ID, 3, Position, Speed, ACC);

        // Control the gripper based on the saved state
        controlGripper(gripperBuffer[i]);

        delay(1000); // Adjust delay as needed for smoother and more precise movement

        // Check if "stop" command is received during execution
        if (Serial.available() > 0) {
            String input = Serial.readStringUntil('\n');
            input.trim();
            if (input.startsWith("stop")) {
                loopRunActive = false;
                Serial.println("Loop run stopped.");
                return;
            }
        }
    }
}

// Function to move the Delta robot in different directions
void moveToPosition(String direction) {
  // if 

  //   if (direction == "MOVE +X") {
  //       moveMotor(1, 100);  // Motor 1 forward
  //       moveMotor(2, -100); // Motor 2 backward
  //       moveMotor(3, 0);    // Motor 3 idle
  //   } 
  //   else if (direction == "MOVE -X") {
  //       moveMotor(1, -100);
  //       moveMotor(2, 100);
  //       moveMotor(3, 0);
  //   } 
  //   else if (direction == "MOVE +Y") {
  //       moveMotor(1, 100);
  //       moveMotor(2, 100);
  //       moveMotor(3, -100);
  //   } 
  //   else if (direction == "MOVE -Y") {
  //       moveMotor(1, -100);
  //       moveMotor(2, -100);
  //       moveMotor(3, 100);
  //   } 
  //   else if (direction == "MOVE +Z") {
  //       moveMotor(1, 100);
  //       moveMotor(2, 100);
  //       moveMotor(3, 100);
  //   } 
  //   else if (direction == "MOVE -Z") {
  //       moveMotor(1, -100);
  //       moveMotor(2, -100);
  //       moveMotor(3, -100);
  //   } 
}

// Conveyor state machine handler - non-blocking
void handleConveyorStateMachine() {
    if (!stepper) return;
    
    switch (conv_state) {
        case ConvState::IDLE:
            // Nothing to do
            break;

        case ConvState::ACCEL_OR_RUN:
            // Running; FastAccelStepper handles timing automatically
            break;

        case ConvState::DECEL_TO_STOP:
            // Wait until stopped, then go to IDLE
            if (!stepper->isRunning()) {
                conv_state = ConvState::IDLE;
            }
            break;

        case ConvState::PENDING_DIRECTION_CHANGE:
            // After decel completes, flip direction and restart
            if (!stepper->isRunning()) {
                start_motion_if_ready();
            }
            break;
    }
}

void setJ4Angle(float angle_deg){
    float clamped = std::clamp(angle_deg, J4_MIN_ANGLE, J4_MAX_ANGLE);

    int targetPos = angleToSTPosition(clamped);

    Serial.print("J4 Orientation Pose: ");
    Serial.print(clamped);
    Serial.print("J4 Orientation Target: ");
    Serial.print(targetPos);

    st.WritePosEx(ORIENT_MOTOR_ID, targetPos, ORIENT_SPEED, ORIENT_ACC );

    Serial.print("Orientation Corrected");

}

void loop() {
    // Handle both state machines simultaneously (non-blocking)
    handleConveyorStateMachine();      // Conveyor runs continuously
    handleInterpolationLoop();         // Interpolation loop runs simultaneously
    
    if (Serial.available() > 0) {
        String input = Serial.readStringUntil('\n');
        input.trim(); // Remove any trailing whitespace or newline characters

        // PRIORITY: Handle grip/release commands FIRST - they must execute immediately
        // These commands must NOT wait for any motion (IK) to finish
        if (input.equalsIgnoreCase("grip") || input.equalsIgnoreCase("close")) {
            controlGripper(true);  // Close gripper
            lastGripperState = true;
        } 
        else if (input.equalsIgnoreCase("release") || input.equalsIgnoreCase("open")) {
            controlGripper(false);  // Open gripper
            lastGripperState = false;
        }
        else if (input.startsWith("interpolation")) {
            interpolationMode = true;
            interpolationIndex = 0; // Reset interpolation index
            
            // Parse mode parameter: interpolation 1 or interpolation 2
            input.remove(0, 13);  // Remove "interpolation"
            input.trim();
            
            if (input.length() > 0) {
                int mode = input.toInt();
                if (mode == 1) {
                    selectedInterpolationMode = MODE_INTERPOLATION;
                    Serial.println("Interpolation mode activated - MODE: INTERPOLATION");
                    Serial.println("Points will be connected with smooth interpolation.");
                } else if (mode == 2) {
                    selectedInterpolationMode = MODE_P2P;
                    Serial.println("Interpolation mode activated - MODE: P2P (Point-to-Point)");
                    Serial.println("Robot will move directly to each saved point using IK.");
                } else {
                    selectedInterpolationMode = MODE_INTERPOLATION;  // Default
                    Serial.println("Invalid mode. Using default: INTERPOLATION");
                }
            } else {
                // No mode specified, use default
                selectedInterpolationMode = MODE_INTERPOLATION;
                Serial.println("Interpolation mode activated - MODE: INTERPOLATION (default)");
                Serial.println("Tip: Use 'interpolation 1' for Interpolation or 'interpolation 2' for P2P mode.");
            }
            
            Serial.println("Now you can save points.");
        } 
        else if (interpolationMode && input.startsWith("save")) {
            input.remove(0, 4);  // Remove "save"
            input.trim();  
            
            // Parse gripper state if specified
            bool gripperState = false;  // Default to release
            if (input.indexOf("grip") != -1 || input.indexOf("close") != -1) {
                gripperState = true;  // Grip/close
            } else if (input.indexOf("release") != -1 || input.indexOf("open") != -1) {
                gripperState = false;  // Release/open
            } else {
                gripperState = lastGripperState;  // Use current state if not specified
            }
            
            // Remove gripper keywords to parse coordinates
            input.replace("grip", "");
            input.replace("close", "");
            input.replace("release", "");
            input.replace("open", "");
            input.replace("[", "");  
            input.replace("]", "");
            input.trim();

            Point point;
            sscanf(input.c_str(), "%f,%f,%f", &point.X, &point.Y, &point.Z);
            saveInterpolationPoint(point, gripperState);
        } 
        else if (input.startsWith("run") && interpolationMode) {
            runInterpolation();
        } 
        else if (input.startsWith("circle")) {
            float i, j;
            bool clockwise;
            sscanf(input.c_str(), "circle %f,%f,%d", &i, &j, &clockwise);
            runCircleInterpolation(i, j, clockwise);
        } 
        else if (input.startsWith("bezier")) {
            Point p1, p2;
            sscanf(input.c_str(), "bezier [%f,%f,%f],[%f,%f,%f]", &p1.X, &p1.Y, &p1.Z, &p2.X, &p2.Y, &p2.Z);
            runBezierInterpolation(p1, p2);
        } 
        else if (input.startsWith("looprun") && interpolationMode) {
            input.remove(0, 7);  // Remove "looprun"
            input.trim();
            
            int cycleCount = 0;  // Default to infinite
            if (input.length() > 0) {
                cycleCount = input.toInt();
                if (cycleCount <= 0) {
                    cycleCount = 0;  // Ensure 0 for infinite
                }
            }
            
            loopRunInterpolation(cycleCount);
        } 
        else if (input.startsWith("loopruncircle")) {
            float i, j;
            bool clockwise;
            sscanf(input.c_str(), "loopruncircle %f,%f,%d", &i, &j, &clockwise);
            loopRunCircleInterpolation(i, j, clockwise);
        } 
        else if (input.startsWith("stop")) {
            if (loopRunActive) {
                loopRunActive = false;
                segmentInProgress = false;
                // Reset cycle tracking
                targetCycleCount = 0;
                completedCycles = 0;
                Serial.println("Interpolation loop stopped.");
            } else {
                Serial.println("No active interpolation loop to stop.");
            }
        } 
        else if (input.startsWith("FK")) {
            interpolationMode = false;
            input.remove(0, 2);
            input.trim();
            input.replace("[", "");
            input.replace("]", "");

            Angle angleposition;
            sscanf(input.c_str(), "%f,%f,%f", &angleposition.Theta1, &angleposition.Theta2, &angleposition.Theta3);

            Point point;
            if (Dkinematics.ForwardKinematicsCalculations(angleposition, point)) {
                Serial.print("FK Result -> X: ");
                Serial.print(point.X);
                Serial.print(", Y: ");
                Serial.print(point.Y);
                Serial.print(", Z: ");
                Serial.println(point.Z);

                moveServosSynchronized(angleposition.Theta1, angleposition.Theta2, angleposition.Theta3);

                lastTheta1 = angleposition.Theta1;
                lastTheta2 = angleposition.Theta2;
                lastTheta3 = angleposition.Theta3;
            } else {
                Serial.println("FK Calculation failed.");
            }
        } 
        else if (input.startsWith("IK")) {
            interpolationMode = false;
            input.remove(0, 2);
            input.trim();
            input.replace("[", "");
            input.replace("]", "");

            Point point;
            sscanf(input.c_str(), "%f,%f,%f", &point.X, &point.Y, &point.Z);

            Angle angleposition;
            if (Dkinematics.InverseKinematicsCalculations(point, angleposition)) {
                Serial.print("IK Result -> Theta1: ");
                Serial.print(angleposition.Theta1);
                Serial.print(", Theta2: ");
                Serial.print(angleposition.Theta2);
                Serial.print(", Theta3: ");
                Serial.println(angleposition.Theta3);

                moveServosSynchronized(angleposition.Theta1, angleposition.Theta2, angleposition.Theta3);

                lastTheta1 = angleposition.Theta1;
                lastTheta2 = angleposition.Theta2;
                lastTheta3 = angleposition.Theta3;
            } else {
                Serial.println("IK Calculation failed.");
            }
        } 
        else if (input.startsWith("orin")) {
            input.remove(0, 4);
            input.trim();
            float angle = input.toFloat();
            setJ4Angle(angle);
        }
        else if (input.startsWith("suck")) {
            // Legacy vacuum gripper command
            controlVacuumGripper(true);
            lastGripperState = true;
        }
        else if (input.equalsIgnoreCase("vacuum_release")) {
            // Legacy vacuum gripper command
            controlVacuumGripper(false);
            lastGripperState = false;
        } 
        else if (input.startsWith("move")) {
            moveToPosition(input);
        } 
        else if (input.startsWith("home")) {
            interpolationMode = false;
            moveToHomePositions();
        } 
        else if (input.equalsIgnoreCase("StartStepper") || input.equalsIgnoreCase("StartConveyor")) {
            if (!stepper) {
                Serial.println(F("Stepper not initialized"));
            } else if (!stepper->isRunning()) {
                start_motion_if_ready();
                Serial.println(F("Conveyor started"));
            } else {
                Serial.println(F("Conveyor already running"));
            }
        }
        else if (input.equalsIgnoreCase("StopStepper") || input.equalsIgnoreCase("StopConveyor")) {
            if (!stepper) {
                Serial.println(F("Stepper not initialized"));
            } else if (stepper->isRunning()) {
                request_smooth_stop();
                Serial.println(F("Conveyor stopping (smooth decel)"));
            } else {
                Serial.println(F("Conveyor already stopped"));
                conv_state = ConvState::IDLE;
            }
        }
        else if (input.startsWith("SetSpeed")) {
            input.remove(0, 8); // Remove "SetSpeed"
            input.trim();
            long val = input.toInt(); // steps/s
            if (val > 0 && val <= 50000) {
                target_speed_hz = (uint32_t)val;
                if (stepper) {
                    stepper->setSpeedInHz(target_speed_hz);
                }
                Serial.print(F("Speed set to "));
                Serial.print(target_speed_hz);
                Serial.println(F(" steps/s"));
                // If running, speed changes smoothly on the fly
            } else {
                Serial.println(F("Invalid speed. Use a value between 1 and 50000 steps/s"));
            }
        }
        else if (input.startsWith("SetMotorSpeed")) {
            input.remove(0, 13); // Remove "SetMotorSpeed"
            input.trim();
            long val = input.toInt(); // Speed value (0-3073)
            if (val >= 0 && val <= 3073) {
                motorSpeed = (uint16_t)val;
                Serial.print(F("Motor speed set to "));
                Serial.print(motorSpeed);
                Serial.println(F(" (for interpolation/P2P movements)"));
            } else {
                Serial.println(F("Invalid motor speed. Use a value between 0 and 3073"));
            }
        }
        else if (input.startsWith("SetAcceleration")) {
            input.remove(0, 15); // Remove "SetAcceleration"
            input.trim();
            long val = input.toInt(); // steps/s^2
            if (val > 0 && val <= 50000) {
                target_accel_hz2 = (uint32_t)val;
                if (stepper) {
                    stepper->setAcceleration(target_accel_hz2);
                }
                Serial.print(F("Acceleration set to "));
                Serial.print(target_accel_hz2);
                Serial.println(F(" steps/s^2"));
            } else {
                Serial.println(F("Invalid acceleration. Use a value between 1 and 50000 steps/s^2"));
            }
        }
        else if (input.equalsIgnoreCase("Forward")) {
            if (!stepper) {
                Serial.println(F("Stepper not initialized"));
            } else if (desired_forward) {
                Serial.println(F("Direction already Forward"));
            } else {
                Serial.println(F("Queuing Forward: decel → flip → accel"));
                smooth_change_direction();
            }
        }
        else if (input.equalsIgnoreCase("Backward")) {
            if (!stepper) {
                Serial.println(F("Stepper not initialized"));
            } else if (!desired_forward) {
                Serial.println(F("Direction already Backward"));
            } else {
                Serial.println(F("Queuing Backward: decel → flip → accel"));
                smooth_change_direction();
            }
        }
        else if (input.equalsIgnoreCase("ChangeDirection")) {
            if (!stepper) {
                Serial.println(F("Stepper not initialized"));
            } else {
                Serial.println(F("ChangeDirection: decel → flip → accel"));
                smooth_change_direction();
            }
        }
        else if (input.equalsIgnoreCase("Status")) {
            print_system_status();  // Show both conveyor and interpolation
        }
        else if (input.equalsIgnoreCase("ConveyorStatus")) {
            print_conveyor_status();
        }
        else if (input.equalsIgnoreCase("InterpolationStatus") || input.equalsIgnoreCase("LoopStatus")) {
            print_interpolation_status();
        }
        else {
            Serial.println(F("Invalid command. Available commands:"));
            Serial.println(F(""));
            Serial.println(F("=== Robot Commands ==="));
            Serial.println(F("  interpolation [mode] - Enter interpolation mode"));
            Serial.println(F("      mode 1: INTERPOLATION (smooth path between points)"));
            Serial.println(F("      mode 2: P2P (direct IK to each point)"));
            Serial.println(F("      Example: 'interpolation 1' or 'interpolation 2'"));
            Serial.println(F("  save [x,y,z] - Save point with current gripper state"));
            Serial.println(F("  save [x,y,z] grip - Save point with GRIP action"));
            Serial.println(F("  save [x,y,z] release - Save point with RELEASE action"));
            Serial.println(F("  run - Execute saved points (uses selected mode)"));
            Serial.println(F("  looprun - Loop through points continuously (non-blocking!)"));
            Serial.println(F("  stop - Stop interpolation loop"));
            Serial.println(F("  IK [x,y,z] - Move using inverse kinematics"));
            Serial.println(F("  FK [θ1,θ2,θ3] - Move using forward kinematics"));
            Serial.println(F("  grip / close - Close gripper (servo ID 7)"));
            Serial.println(F("  release / open - Open gripper (servo ID 7)"));
            Serial.println(F("  4th axis orientation - orin <angle>"));
            Serial.println(F("  home - Return to home position"));
            Serial.println(F(""));
            Serial.println(F("=== Conveyor Commands (runs simultaneously!) ==="));
            Serial.println(F("  StartStepper - Start conveyor"));
            Serial.println(F("  StopStepper - Stop conveyor"));
            Serial.println(F("  SetSpeed <val> - Set speed (1-50000 steps/s)"));
            Serial.println(F("  SetAcceleration <val> - Set accel (1-50000 steps/s²)"));
            Serial.println(F("  Forward - Set forward direction"));
            Serial.println(F("  Backward - Set backward direction"));
            Serial.println(F("  ChangeDirection - Toggle direction"));
            Serial.println(F(""));
            Serial.println(F("=== Status Commands ==="));
            Serial.println(F("  Status - Show system status (both)"));
            Serial.println(F("  ConveyorStatus - Show conveyor status only"));
            Serial.println(F("  InterpolationStatus - Show interpolation status only"));
            Serial.println(F(""));
            Serial.println(F("💡 TIP: Conveyor and Interpolation can run at the same time!"));
        }
    }
}
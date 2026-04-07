import sys
import serial
import platform
import math
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QFrame, QSpinBox, QGroupBox, QDial, QScrollBar, 
    QDoubleSpinBox, QCheckBox, QRadioButton, QStyleOption, QFontComboBox, QSlider, QButtonGroup,
    QListWidget, QListWidgetItem, QDialog, QDialogButtonBox, QComboBox, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QShortcut, QKeySequence
from PyQt6.QtWidgets import QSizePolicy

class EditPointDialog(QDialog):
    """Dialog for editing a point's coordinates, gripper state, and speed"""
    def __init__(self, point_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Point")
        self.setModal(True)
        self.setMinimumWidth(400)
        
        layout = QVBoxLayout()
        
        # X, Y, Z inputs
        coords_layout = QHBoxLayout()
        coords_layout.addWidget(QLabel("X:"))
        self.x_edit = QLineEdit(str(point_data['x']))
        coords_layout.addWidget(self.x_edit)
        
        coords_layout.addWidget(QLabel("Y:"))
        self.y_edit = QLineEdit(str(point_data['y']))
        coords_layout.addWidget(self.y_edit)
        
        coords_layout.addWidget(QLabel("Z:"))
        self.z_edit = QLineEdit(str(point_data['z']))
        coords_layout.addWidget(self.z_edit)
        
        layout.addLayout(coords_layout)
        
        # Gripper state
        gripper_layout = QHBoxLayout()
        gripper_layout.addWidget(QLabel("Gripper:"))
        self.gripper_combo = QComboBox()
        self.gripper_combo.addItem("Release")
        self.gripper_combo.addItem("Grip")
        if point_data['gripper'] == "grip":
            self.gripper_combo.setCurrentIndex(1)
        else:
            self.gripper_combo.setCurrentIndex(0)
        self.gripper_combo.setFixedWidth(120)
        self.gripper_combo.setStyleSheet("""
            QComboBox {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 12px;
            }
            QComboBox:hover {
                border: 1px solid #64748b;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #94a3b8;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f1f5f9;
                selection-background-color: #2563eb;
                border: 1px solid #475569;
                border-radius: 4px;
            }
        """)
        gripper_layout.addWidget(self.gripper_combo)
        gripper_layout.addStretch()
        layout.addLayout(gripper_layout)
        
        # Speed input
        speed_layout = QHBoxLayout()
        speed_layout.addWidget(QLabel("Speed (0.0 - 1.0):"))
        self.speed_edit = QLineEdit(f"{point_data['speed']:.2f}")
        self.speed_edit.setPlaceholderText("1.00")
        speed_layout.addWidget(self.speed_edit)
        speed_layout.addStretch()
        layout.addLayout(speed_layout)
        
        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        self.setLayout(layout)
    
    def get_point_data(self):
        """Get the edited point data"""
        try:
            x = float(self.x_edit.text())
            y = float(self.y_edit.text())
            z = float(self.z_edit.text())
            gripper = "grip" if self.gripper_combo.currentIndex() == 1 else "release"
            speed = float(self.speed_edit.text())
            if speed < 0.0:
                speed = 0.0
            if speed > 1.0:
                speed = 1.0
        except ValueError:
            # Default values if parsing fails
            x = 0.0
            y = 0.0
            z = 0.0
            gripper = "release"
            speed = 1.0
        
        return {
            'x': x,
            'y': y,
            'z': z,
            'gripper': gripper,
            'speed': speed
        }

class RobotControlUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Robot Control UI")
        self.setGeometry(100, 100, 1200, 800)
        self.setMinimumSize(1000, 600)  # Make window resizable
        self.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #020617, stop:0.5 #0f172a, stop:1 #172554);
                color: #f1f5f9;
                font-family: Arial, sans-serif;
                font-size: 14px;
            }
            QGroupBox {
                border: 1px solid rgba(51, 65, 85, 0.5);
                border-radius: 8px;
                margin-top: 10px;
                padding: 0px;
                background-color: rgba(15, 23, 42, 0.8);
            }
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px 22px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
                color: white;
            }
            QPushButton:disabled {
                background-color: #334155;
                color: #94a3b8;
                border: none;
            }
            QLabel {
                font-size: 14px;
                color: #cbd5e1;
                qproperty-alignment: 'AlignCenter';
                background: transparent;
            }
            QLineEdit {
                padding: 8px;
                border: 1px solid #475569;
                border-radius: 6px;
                background-color: #1e293b;
                color: #f1f5f9;
                qproperty-alignment: 'AlignCenter';
            }
            QLineEdit:hover {
                border: 1px solid #64748b;
                background-color: #1e293b;
            }
            QLineEdit::placeholder {
                color: #64748b;
            }
            QSpinBox, QDoubleSpinBox {
                padding: 8px;
                border: 1px solid #475569;
                border-radius: 6px;
                background-color: #1e293b;
                color: #f1f5f9;
                qproperty-alignment: 'AlignCenter';
            }
            QSpinBox:hover, QDoubleSpinBox:hover {
                border: 1px solid #64748b;
                background-color: #1e293b;
            }
            QCheckBox {
                font-size: 14px;
                color: #f1f5f9;
                background: transparent;
            }
            QRadioButton {
                font-size: 14px;
                color: #f1f5f9;
                background: transparent;
            }
        """)
       
        self.serial_port = None

        # Main Layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # Top Connection Bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(15)
        
        # OS Selection using Radio Buttons
        self.ubuntu_radio = QRadioButton("Ubuntu")
        self.windows_radio = QRadioButton("Windows")
        self.ubuntu_radio.setChecked(True)  # Default to Ubuntu
        self.ubuntu_radio.toggled.connect(self.update_serial_placeholder)
        self.windows_radio.toggled.connect(self.update_serial_placeholder)
        
        # Serial Port Input
        self.serial_input = QLineEdit()
        self.serial_input.setPlaceholderText("Enter port...")
        self.serial_input.setFixedWidth(200)

        self.connect_button = QPushButton("Connect")
        self.connect_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.connect_button.clicked.connect(self.connect_serial)

        # Add widgets to the top bar
        os_label = QLabel("OS:")
        os_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        top_bar.addWidget(os_label)
        top_bar.addWidget(self.ubuntu_radio)
        top_bar.addWidget(self.windows_radio)
        
        serial_label = QLabel("Serial Port:")
        serial_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        top_bar.addWidget(serial_label)
        top_bar.addWidget(self.serial_input)
        top_bar.addWidget(self.connect_button)
        top_bar.addStretch()

        # Gripper Type Selection
        gripper_type_label = QLabel("Gripper Type:")
        gripper_type_label.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: bold;")
        
        self.gripper_type_combo = QComboBox()
        self.gripper_type_combo.addItem("Electric")
        self.gripper_type_combo.addItem("Suction")
        self.gripper_type_combo.setCurrentIndex(0)  # Default to Electric
        self.gripper_type_combo.setFixedWidth(100)
        self.gripper_type_combo.setFixedHeight(35)
        self.gripper_type_combo.setStyleSheet("""
            QComboBox {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 12px;
            }
            QComboBox:hover {
                border: 1px solid #64748b;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #94a3b8;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f1f5f9;
                selection-background-color: #2563eb;
                border: 1px solid #475569;
                border-radius: 4px;
            }
        """)
        self.gripper_type_combo.currentIndexChanged.connect(self.on_gripper_type_changed)
        
        top_bar.addWidget(gripper_type_label)
        top_bar.addWidget(self.gripper_type_combo)
        top_bar.addSpacing(10)

        # Gripper Controls at top right
        self.gripper_grip_button = QPushButton("Grip")
        self.gripper_grip_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.gripper_grip_button.clicked.connect(self.handle_grip_button)
        
        self.gripper_release_button = QPushButton("Release")
        self.gripper_release_button.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #b91c1c;
            }
        """)
        self.gripper_release_button.clicked.connect(self.handle_release_button)
        
        # Add Home button
        self.home_button = QPushButton("Home")
        self.home_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.home_button.clicked.connect(lambda: self.send_command("home"))
        
        top_bar.addWidget(self.gripper_grip_button)
        top_bar.addWidget(self.gripper_release_button)
        top_bar.addWidget(self.home_button)

        main_layout.addLayout(top_bar)

        # Main Control Area - Organized Single Page Layout
        main_control_area = QVBoxLayout()
        main_control_area.setSpacing(20)

        # Three Column Layout with equal widths
        three_column_layout = QHBoxLayout()
        three_column_layout.setSpacing(20)

        # Left Section - Jog Mode
        left_section = QVBoxLayout()
        left_section.setSpacing(15)
        
        # Create a container widget for left section with fixed stretch
        left_container = QWidget()
        left_container.setLayout(left_section)
        left_container.setMinimumWidth(300)
        left_container.setMaximumWidth(350)

        # Jog Mode Group
        jog_group = QGroupBox("")
        jog_main_layout = QVBoxLayout()
        jog_main_layout.setSpacing(10)
        jog_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Add Jog Mode toggle button in place of title
        self.jog_button = QPushButton("Jog Mode")
        self.jog_button.setCheckable(True)
        self.jog_button.setChecked(False)
        self.jog_button.setFixedHeight(40)
        self.jog_button.clicked.connect(self.toggle_jog_mode)
        self.jog_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #f1f5f9;
                font-weight: bold;
                padding: 8px 20px;
                border-radius: 6px;
                font-size: 14px;
            }
            QPushButton:checked {
                background-color: #2563eb;
            }
            QPushButton:hover {
                background-color: #475569;
            }
            QPushButton:checked:hover {
                background-color: #1d4ed8;
            }
        """)
        jog_main_layout.addWidget(self.jog_button)
        
        jog_layout = QHBoxLayout()
        jog_layout.setSpacing(10)
        
        # Counter for the buttons
        self.forward_counter = 0
        self.backward_counter = 0
        self.up_counter = 0
        self.down_counter = 0
        self.left_counter = 0
        self.right_counter = 0        
        
        # Create buttons with text labels in 2x3 grid
        buttons_layout = QGridLayout()
        buttons_layout.setSpacing(10)
        
        self.btn_right = QPushButton("+X")
        self.btn_left = QPushButton("-X")
        self.btn_up = QPushButton("+Y")
        self.btn_down = QPushButton("-Y")
        self.btn_forward = QPushButton("+Z")
        self.btn_backward = QPushButton("-Z")

        # Style buttons
        arrow_buttons = [self.btn_forward, self.btn_backward, 
                        self.btn_up, self.btn_down, 
                        self.btn_left, self.btn_right]
        for btn in arrow_buttons:
            btn.setFixedSize(80, 50)
            btn.setEnabled(False)  # Disabled by default until Jog Mode is enabled
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #334155; 
                    font-size: 14px; 
                    color: #f1f5f9;
                    border-radius: 6px;
                    border: 1px solid #475569;
                    font-weight: bold;
                }
                QPushButton:hover:enabled {
                    background-color: #475569;
                }
                QPushButton:disabled {
                    background-color: #334155; 
                    color: #94a3b8;
                }
            """)

        # Add buttons in 2x3 grid
        buttons_layout.addWidget(self.btn_right, 0, 0)
        buttons_layout.addWidget(self.btn_left, 0, 1)
        buttons_layout.addWidget(self.btn_up, 1, 0)
        buttons_layout.addWidget(self.btn_down, 1, 1)
        buttons_layout.addWidget(self.btn_forward, 2, 0)
        buttons_layout.addWidget(self.btn_backward, 2, 1)

        # Connect buttons
        self.btn_forward.clicked.connect(lambda: self.handle_button_click("forward"))
        self.btn_backward.clicked.connect(lambda: self.handle_button_click("backward"))
        self.btn_up.clicked.connect(lambda: self.handle_button_click("up"))
        self.btn_down.clicked.connect(lambda: self.handle_button_click("down"))
        self.btn_left.clicked.connect(lambda: self.handle_button_click("left"))
        self.btn_right.clicked.connect(lambda: self.handle_button_click("right"))

        jog_layout.addLayout(buttons_layout)

        # Step & Speed Controls (beside buttons)
        controls_layout = QVBoxLayout()
        controls_layout.setSpacing(8)
        
        # Add spacer to align Step label with second row of buttons
        controls_layout.addSpacing(2)
        
        step_label = QLabel("Step:")
        step_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.step_input = QLineEdit()
        self.step_input.setText("50")
        self.step_input.setFixedWidth(120)  # Reduced width for better ratio
        self.step_input.setFixedHeight(35)
        self.step_input.setAlignment(Qt.AlignmentFlag.AlignCenter)

        speed_label = QLabel("Speed:")
        speed_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.speed_input = QLineEdit()
        self.speed_input.setText("1")
        self.speed_input.setFixedWidth(120)  # Reduced width for better ratio
        self.speed_input.setFixedHeight(35)
        self.speed_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_input.setToolTip("Enter value between 0 to 1 for speed")
        self.speed_input.editingFinished.connect(self.validate_speed_input)

        controls_layout.addWidget(step_label)
        controls_layout.addWidget(self.step_input)
        controls_layout.addSpacing(2)
        controls_layout.addWidget(speed_label)
        controls_layout.addWidget(self.speed_input)
        controls_layout.addStretch()

        jog_layout.addLayout(controls_layout)
        jog_main_layout.addLayout(jog_layout)
        jog_group.setLayout(jog_main_layout)
        left_section.addWidget(jog_group)
        
        # Add IK section below Jog Mode in left column
        ik_group = QGroupBox("")
        ik_main_layout = QVBoxLayout()
        ik_main_layout.setSpacing(10)
        ik_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Add title inside the group
        ik_title = QLabel("IK (Inverse Kinematics)")
        ik_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #f1f5f9; margin-bottom: 5px;")
        ik_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        ik_main_layout.addWidget(ik_title)
        
        ik_layout = QVBoxLayout()
        ik_layout.setSpacing(10)

        # X, Y, Z inputs
        xyz_layout = QGridLayout()
        xyz_layout.setSpacing(10)
        
        x_label = QLabel("X:")
        self.ik_x_input = QLineEdit()
        self.ik_x_input.setObjectName("ik_x_input")
        self.ik_x_input.setPlaceholderText("X")

        y_label = QLabel("Y:")
        self.ik_y_input = QLineEdit()
        self.ik_y_input.setObjectName("ik_y_input")
        self.ik_y_input.setPlaceholderText("Y")

        z_label = QLabel("Z:")
        self.ik_z_input = QLineEdit()
        self.ik_z_input.setObjectName("ik_z_input")
        self.ik_z_input.setPlaceholderText("Z")

        xyz_layout.addWidget(x_label, 0, 0)
        xyz_layout.addWidget(self.ik_x_input, 0, 1)
        xyz_layout.addWidget(y_label, 1, 0)
        xyz_layout.addWidget(self.ik_y_input, 1, 1)
        xyz_layout.addWidget(z_label, 2, 0)
        xyz_layout.addWidget(self.ik_z_input, 2, 1)
        
        ik_layout.addLayout(xyz_layout)

        # Buttons layout
        buttons_row1 = QHBoxLayout()
        buttons_row1.setSpacing(10)
        
        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.setFixedHeight(40)
        self.calculate_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.calculate_button.clicked.connect(self.calculate_ik)
        buttons_row1.addWidget(self.calculate_button)
        
        ik_layout.addLayout(buttons_row1)
        
        buttons_row2 = QHBoxLayout()
        buttons_row2.setSpacing(10)

        self.execute_button = QPushButton("Execute")
        self.execute_button.setFixedHeight(40)
        self.execute_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.execute_button.clicked.connect(self.execute_motion)

        self.stop_button = QPushButton("Stop")
        self.stop_button.setFixedHeight(40)
        self.stop_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.stop_button.clicked.connect(lambda: self.send_command("stop"))
        
        buttons_row2.addWidget(self.execute_button)
        buttons_row2.addWidget(self.stop_button)
        
        ik_layout.addLayout(buttons_row2)
        ik_main_layout.addLayout(ik_layout)
        ik_group.setLayout(ik_main_layout)
        left_section.addWidget(ik_group)
        
        three_column_layout.addWidget(left_container, 0)  # Reduced stretch for smaller width

        # Middle Section - Interpolation
        middle_section = QVBoxLayout()
        middle_section.setSpacing(15)
        
        # Create a container widget for middle section
        middle_container = QWidget()
        middle_container.setLayout(middle_section)
        middle_container.setMinimumWidth(380)
        middle_container.setMaximumWidth(450)

        # Interpolation Group
        interp_group = QGroupBox("")
        interp_group.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        interp_main_layout = QVBoxLayout()
        interp_main_layout.setSpacing(10)
        interp_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Add title inside the group
        interp_title = QLabel("Interpolation")
        interp_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #f1f5f9; margin-bottom: 5px;")
        interp_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        interp_main_layout.addWidget(interp_title)
        
        interp_layout = QVBoxLayout()
        interp_layout.setSpacing(12)  # Increased spacing for better organization
        
        # Mode and Gripper State Section - Side by Side
        mode_gripper_layout = QVBoxLayout()
        mode_gripper_layout.setSpacing(5)
        
        # Labels row
        labels_row = QHBoxLayout()
        labels_row.setSpacing(20)
        
        mode_label = QLabel("Mode:")
        mode_label.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: bold;")
        mode_label.setFixedWidth(120)
        
        gripper_state_label = QLabel("Gripper State:")
        gripper_state_label.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: bold;")
        gripper_state_label.setFixedWidth(120)
        
        cycles_label = QLabel("Cycles:")
        cycles_label.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: bold;")
        cycles_label.setFixedWidth(120)
        
        labels_row.addWidget(mode_label)
        labels_row.addWidget(gripper_state_label)
        labels_row.addWidget(cycles_label)
        labels_row.addStretch()
        
        # Dropdowns row
        dropdowns_row = QHBoxLayout()
        dropdowns_row.setSpacing(20)
        
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Interpolation")
        self.mode_combo.addItem("P2P")
        self.mode_combo.setCurrentIndex(0)  # Default to Interpolation
        self.mode_combo.setFixedWidth(120)
        self.mode_combo.setFixedHeight(35)
        self.mode_combo.setStyleSheet("""
            QComboBox {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 13px;
            }
            QComboBox:hover {
                border: 1px solid #64748b;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #94a3b8;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f1f5f9;
                selection-background-color: #2563eb;
                border: 1px solid #475569;
                border-radius: 4px;
            }
        """)
        
        self.gripper_state_combo = QComboBox()
        self.gripper_state_combo.addItem("Release")
        self.gripper_state_combo.addItem("Grip")
        self.gripper_state_combo.setCurrentIndex(0)  # Default to Release
        self.gripper_state_combo.setFixedWidth(120)
        self.gripper_state_combo.setFixedHeight(35)
        self.gripper_state_combo.setStyleSheet("""
            QComboBox {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 13px;
            }
            QComboBox:hover {
                border: 1px solid #64748b;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #94a3b8;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f1f5f9;
                selection-background-color: #2563eb;
                border: 1px solid #475569;
                border-radius: 4px;
            }
        """)
        
        # Cycles input field
        self.cycle_count_input = QLineEdit()
        self.cycle_count_input.setPlaceholderText("∞")
        self.cycle_count_input.setFixedWidth(120)
        self.cycle_count_input.setFixedHeight(35)
        self.cycle_count_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cycle_count_input.setStyleSheet("""
            QLineEdit {
                padding: 5px;
                border: 1px solid #475569;
                border-radius: 6px;
                background-color: #1e293b;
                color: #f1f5f9;
                font-size: 12px;
            }
            QLineEdit:hover {
                border: 1px solid #64748b;
            }
            QLineEdit::placeholder {
                color: #64748b;
            }
        """)
        self.cycle_count_input.setToolTip("Enter number of cycles to run (leave empty for infinite)")
        
        dropdowns_row.addWidget(self.mode_combo)
        dropdowns_row.addWidget(self.gripper_state_combo)
        dropdowns_row.addWidget(self.cycle_count_input)
        dropdowns_row.addStretch()
        
        mode_gripper_layout.addLayout(labels_row)
        mode_gripper_layout.addLayout(dropdowns_row)
        
        interp_layout.addLayout(mode_gripper_layout)
        
        # Add mode description
        self.mode_description_label = QLabel("Smooth path between points")
        self.mode_description_label.setStyleSheet("color: #94a3b8; font-size: 11px; font-style: italic; margin-bottom: 5px;")
        self.mode_description_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        interp_layout.addWidget(self.mode_description_label)
        
        # Connect mode change to update description
        self.mode_combo.currentIndexChanged.connect(self.update_mode_description)
        
        interp_layout.addSpacing(5)  # Add spacing after mode description

        # Save Points Section
        save_points_label = QLabel("Save Points:")
        save_points_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        save_points_label.setStyleSheet("color: #cbd5e1; font-size: 13px; font-weight: bold; margin-bottom: 5px;")
        interp_layout.addWidget(save_points_label)
        
        save_points_layout = QHBoxLayout()
        save_points_layout.setSpacing(8)
        
        self.x_input = QLineEdit()
        self.x_input.setPlaceholderText("X")
        self.x_input.setFixedWidth(100)
        
        self.y_input = QLineEdit()
        self.y_input.setPlaceholderText("Y")
        self.y_input.setFixedWidth(100)
        
        self.z_input = QLineEdit()
        self.z_input.setPlaceholderText("Z")
        self.z_input.setFixedWidth(100)
        
        self.save_button = QPushButton("Save")
        self.save_button.setFixedHeight(35)
        self.save_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 8px 20px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.save_button.clicked.connect(self.save_points)
        
        save_points_layout.addWidget(self.x_input)
        save_points_layout.addWidget(self.y_input)
        save_points_layout.addWidget(self.z_input)
        save_points_layout.addWidget(self.save_button)
        interp_layout.addLayout(save_points_layout)

        # Motor Speed Control Section
        interp_layout.addSpacing(5)  # Add spacing before speed section
        
        speed_control_layout = QHBoxLayout()
        speed_control_layout.setSpacing(10)
        
        speed_label = QLabel("Motor Speed:")
        speed_label.setStyleSheet("color: #cbd5e1; font-size: 12px; font-weight: bold;")
        speed_label.setFixedWidth(90)
        
        # Slider for speed (0-1 range)
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setMinimum(0)
        self.speed_slider.setMaximum(100)  # 0-100 for 0.00-1.00 (0.01 increments)
        # Default to ~0.49 (maps to ~1500, which is the firmware default)
        self.speed_slider.setValue(49)  # Default to match firmware default speed (1500)
        self.speed_slider.setFixedWidth(200)
        self.speed_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                border: 1px solid #475569;
                height: 6px;
                background: #1e293b;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #2563eb;
                border: 1px solid #1d4ed8;
                width: 16px;
                height: 16px;
                margin: -5px 0;
                border-radius: 8px;
            }
            QSlider::handle:horizontal:hover {
                background: #1d4ed8;
            }
            QSlider::sub-page:horizontal {
                background: #2563eb;
                border-radius: 3px;
            }
        """)
        
        # Label to show current slider value
        self.speed_value_label = QLabel("0.49")
        self.speed_value_label.setStyleSheet("color: #f1f5f9; font-size: 12px; font-weight: bold;")
        self.speed_value_label.setFixedWidth(40)
        self.speed_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Set button
        self.set_speed_button = QPushButton("Set")
        self.set_speed_button.setFixedSize(60, 30)
        self.set_speed_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 5px 10px;
                border-radius: 6px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.set_speed_button.clicked.connect(self.set_motor_speed)
        
        # Connect slider value change to update label
        self.speed_slider.valueChanged.connect(self.update_speed_label)
        
        speed_control_layout.addWidget(speed_label)
        speed_control_layout.addWidget(self.speed_slider)
        speed_control_layout.addWidget(self.speed_value_label)
        speed_control_layout.addWidget(self.set_speed_button)
        speed_control_layout.addStretch()
        
        interp_layout.addLayout(speed_control_layout)

        # Add spacing before action buttons
        interp_layout.addSpacing(10)

        # Run, Loop, and Stop Buttons Row
        run_loop_stop_layout = QHBoxLayout()
        run_loop_stop_layout.setSpacing(10)
        
        self.run_button = QPushButton("Run")
        self.run_button.setFixedSize(73, 40)
        self.run_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:enabled {
                background-color: #334155;
                color: #f1f5f9;
            }
            QPushButton:hover:enabled {
                background-color: #475569;
            }
        """)
        self.run_button.setEnabled(False)
        self.run_button.clicked.connect(lambda: self.send_command("run"))

        self.loop_button = QPushButton("Loop")
        self.loop_button.setFixedSize(73, 40)
        self.loop_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:enabled {
                background-color: #334155;
                color: #f1f5f9;
            }
            QPushButton:hover:enabled {
                background-color: #475569;
            }
        """)
        self.loop_button.setEnabled(False)
        self.loop_button.clicked.connect(self.start_loop_with_cycles)

        self.stop_interp_button = QPushButton("Stop")
        self.stop_interp_button.setFixedSize(73, 40)
        self.stop_interp_button.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-weight: bold;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #b91c1c;
            }
        """)
        self.stop_interp_button.clicked.connect(self.stop_interpolation)

        run_loop_stop_layout.addWidget(self.run_button)
        run_loop_stop_layout.addWidget(self.loop_button)
        run_loop_stop_layout.addWidget(self.stop_interp_button)
        interp_layout.addLayout(run_loop_stop_layout)

        interp_main_layout.addLayout(interp_layout)
        interp_group.setLayout(interp_main_layout)
        middle_section.addWidget(interp_group)
        
        # Conveyor Control Section
        conveyor_group = QGroupBox("")
        conveyor_main_layout = QVBoxLayout()
        conveyor_main_layout.setSpacing(10)
        conveyor_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Add title inside the group
        conveyor_title = QLabel("Conveyor Control")
        conveyor_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #f1f5f9; margin-bottom: 5px;")
        conveyor_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        conveyor_main_layout.addWidget(conveyor_title)
        
        conveyor_layout = QVBoxLayout()
        conveyor_layout.setSpacing(10)

        # Start/Stop Control
        start_stop_conveyor_layout = QHBoxLayout()
        start_stop_conveyor_layout.setSpacing(10)
        
        self.start_conveyor_button = QPushButton("Start")
        self.start_conveyor_button.setFixedHeight(40)
        self.start_conveyor_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 10px 15px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.start_conveyor_button.clicked.connect(self.start_conveyor)

        self.stop_conveyor_button = QPushButton("Stop")
        self.stop_conveyor_button.setFixedHeight(40)
        self.stop_conveyor_button.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-weight: bold;
                padding: 10px 15px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #b91c1c;
            }
        """)
        self.stop_conveyor_button.clicked.connect(self.stop_conveyor)

        start_stop_conveyor_layout.addWidget(self.start_conveyor_button)
        start_stop_conveyor_layout.addWidget(self.stop_conveyor_button)
        conveyor_layout.addLayout(start_stop_conveyor_layout)

        # Direction Control
        direction_layout = QHBoxLayout()
        direction_layout.setSpacing(10)
        
        direction_label = QLabel("Direction:")
        direction_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        direction_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        direction_label.setFixedWidth(90)
        
        self.change_direction_button = QPushButton("Change Direction")
        self.change_direction_button.setFixedHeight(35)
        self.change_direction_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #f1f5f9;
                font-weight: bold;
                padding: 8px 12px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #475569;
            }
        """)
        self.change_direction_button.clicked.connect(lambda: self.send_command("ChangeDirection"))
        
        direction_layout.addWidget(direction_label)
        direction_layout.addWidget(self.change_direction_button)
        direction_layout.addStretch()
        conveyor_layout.addLayout(direction_layout)

        # Speed Control
        speed_layout = QHBoxLayout()
        speed_layout.setSpacing(10)
        
        speed_label = QLabel("Speed:")
        speed_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        speed_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        speed_label.setFixedWidth(90)
        
        self.conveyor_speed_input = QLineEdit()
        self.conveyor_speed_input.setPlaceholderText("1000")
        self.conveyor_speed_input.setFixedWidth(100)
        
        self.set_speed_button = QPushButton("Set")
        self.set_speed_button.setFixedSize(80, 35)
        self.set_speed_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 6px 10px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.set_speed_button.clicked.connect(self.set_conveyor_speed)
        
        speed_layout.addWidget(speed_label)
        speed_layout.addWidget(self.conveyor_speed_input)
        speed_layout.addWidget(self.set_speed_button)
        speed_layout.addStretch()
        conveyor_layout.addLayout(speed_layout)

        # Acceleration Control
        accel_layout = QHBoxLayout()
        accel_layout.setSpacing(10)
        
        accel_label = QLabel("Acceleration:")
        accel_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        accel_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        accel_label.setFixedWidth(90)
        
        self.accel_input = QLineEdit()
        self.accel_input.setPlaceholderText("500")
        self.accel_input.setFixedWidth(100)
        
        self.set_accel_button = QPushButton("Set")
        self.set_accel_button.setFixedSize(80, 35)
        self.set_accel_button.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;
                color: white;
                font-weight: bold;
                padding: 6px 10px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
        """)
        self.set_accel_button.clicked.connect(self.set_conveyor_acceleration)
        
        accel_layout.addWidget(accel_label)
        accel_layout.addWidget(self.accel_input)
        accel_layout.addWidget(self.set_accel_button)
        accel_layout.addStretch()
        conveyor_layout.addLayout(accel_layout)

        # Status Display
        self.conveyor_status_label = QLabel("Status: Stopped")
        self.conveyor_status_label.setStyleSheet("""
            QLabel {
                background-color: rgba(30, 41, 59, 0.5);
                border: 1px solid rgba(51, 65, 85, 0.5);
                padding: 8px;
                border-radius: 6px;
                color: #94a3b8;
            }
        """)
        conveyor_layout.addWidget(self.conveyor_status_label)

        conveyor_main_layout.addLayout(conveyor_layout)
        conveyor_group.setLayout(conveyor_main_layout)
        middle_section.addWidget(conveyor_group)
        
        three_column_layout.addWidget(middle_container, 1)

        # Right Column - Position Visualization
        right_section = QVBoxLayout()
        right_section.setSpacing(15)
        
        # Create a container widget for right section
        right_container = QWidget()
        right_container.setLayout(right_section)
        right_container.setMinimumWidth(550)
        right_container.setMaximumWidth(650)

        # Position Visualization Group
        vis_group = QGroupBox("")
        vis_group.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        vis_main_layout = QVBoxLayout()
        vis_main_layout.setSpacing(10)
        vis_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Add title inside the group
        vis_title = QLabel("Position Visualization")
        vis_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #f1f5f9; margin-bottom: 5px;")
        vis_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        vis_main_layout.addWidget(vis_title)
        
        vis_layout = QVBoxLayout()
        vis_layout.setSpacing(10)
        
        # Clear Points button at top of Position Visualization
        clear_button_layout = QHBoxLayout()
        clear_button_layout.setSpacing(10)
        
        self.clear_points_button = QPushButton("Clear Points")
        self.clear_points_button.setFixedHeight(35)
        self.clear_points_button.setStyleSheet("""
            QPushButton {
                background-color: #dc2626;
                color: white;
                font-weight: bold;
                padding: 8px 20px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #b91c1c;
            }
        """)
        self.clear_points_button.clicked.connect(self.clear_points)
        
        clear_button_layout.addWidget(self.clear_points_button)
        clear_button_layout.addStretch()
        vis_layout.addLayout(clear_button_layout)
        
        # Create list widget to display editable point list
        self.points_list_widget = QListWidget()
        self.points_list_widget.setStyleSheet("""
            QListWidget {
                background-color: rgba(15, 23, 42, 0.9);
                border: 2px solid rgba(71, 85, 105, 0.8);
                border-radius: 8px;
                padding: 8px;
                color: #f1f5f9;
                font-size: 14px;
            }
            QListWidget::item {
                background-color: rgba(30, 41, 59, 0.9);
                border: 2px solid rgba(71, 85, 105, 0.6);
                border-radius: 6px;
                padding: 0px;
                margin: 4px;
                min-height: 50px;
            }
            QListWidget::item:hover {
                background-color: rgba(51, 65, 85, 0.9);
                border: 2px solid rgba(100, 116, 139, 0.8);
            }
            QListWidget::item:selected {
                background-color: rgba(37, 99, 235, 0.4);
                border: 2px solid rgba(37, 99, 235, 0.8);
            }
        """)
        self.points_list_widget.setMinimumHeight(400)
        self.points_list_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        
        vis_layout.addWidget(self.points_list_widget)
        vis_main_layout.addLayout(vis_layout)
        vis_group.setLayout(vis_main_layout)
        right_section.addWidget(vis_group)
        
        three_column_layout.addWidget(right_container, 2)  # Increased stretch for larger width
        
        # Add three column layout to main control area
        main_control_area.addLayout(three_column_layout)
        
        # Status label at bottom
        self.current_motion_label = QLabel("Status: Ready")
        self.current_motion_label.setStyleSheet("padding: 10px; font-size: 14px; color: #94a3b8; background: transparent;")
        self.current_motion_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_control_area.addWidget(self.current_motion_label)

        main_layout.addLayout(main_control_area)

        # Initialize list to store points
        self.saved_points = []
        self.current_interpolation_mode = None  # Track the current mode when points are being saved
        self.os_check_box = QCheckBox("Running on Ubuntu")
        self.os_check_box.setChecked(platform.system() == "Linux")
        self.os_check_box.setEnabled(False)  # Read-only
        # main_layout.addWidget(self.os_check_box)
        self.current_position = [0, 0, 0]
        self.home_button.clicked.connect(lambda: self.handle_button_click("home"))
        
        # Initialize serial reading timer for CPM data
        self.serial_timer = QTimer()
        self.serial_timer.timeout.connect(self.read_serial_data)
        self.serial_timer.setInterval(100)  # Check every 100ms
        self.serial_buffer = ""  # Buffer for incomplete serial lines


    def connect_serial(self):
        user_input = self.serial_input.text().strip()
        selected_os = "Ubuntu" if self.ubuntu_radio.isChecked() else "Windows"  # Get selected OS

        # Assign default ports if input is empty
        if not user_input:
            port = "/dev/ttyUSB0" if selected_os == "Ubuntu" else "COM3"
        else:
            # Check if user input is already a full port name
            if selected_os == "Ubuntu" and user_input.startswith("/dev/ttyUSB"):
                port = user_input  # Use as is
            elif selected_os == "Windows" and user_input.startswith("COM"):
                port = user_input  # Use as is
            else:
                # Assume input is a number and format accordingly
                try:
                    port_number = int(user_input)
                    port = f"/dev/ttyUSB{port_number}" if selected_os == "Ubuntu" else f"COM{port_number}"
                except ValueError:
                    self.current_motion_label.setText("Invalid input! Enter a valid port number.")
                    return

        # Attempt to connect to the serial port
        try:
            self.serial_port = serial.Serial(port, 115200, timeout=1)
            self.serial_port.flush()
            self.current_motion_label.setText(f"Connected to {port}")
            # Start reading serial data
            self.serial_timer.start()
            self.serial_buffer = ""  # Clear buffer on connect
            # Send initial gripper type selection to firmware
            initial_gripper_type = self.gripper_type_combo.currentIndex() + 1
            self.send_command(f"SetGripperType {initial_gripper_type}")
        except Exception as e:
            self.current_motion_label.setText(f"Failed to connect: {e}")
            self.serial_timer.stop()
    
    # Define the stop_interpolation method
    def stop_interpolation(self):
        # Send the stop command to stop the motion loop
        self.send_command("stop")
        print("Interpolation motion stopped. Points are preserved.")

        # Deactivate Run and Loop buttons
        self.run_button.setEnabled(False)
        self.run_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
        """)
        self.loop_button.setEnabled(False)
        self.loop_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
        """)

        # Save button is always enabled (no need to re-enable)
        # User can save multiple points without limitation

    def reset_counters(self):
        self.forward_counter = 0
        self.backward_counter = 0
        self.up_counter = 0
        self.down_counter = 0
        self.left_counter = 0
        self.right_counter = 0
        print("Counters reset")

    def update_serial_placeholder(self):
        if self.ubuntu_radio.isChecked():
            self.serial_input.setPlaceholderText("Enter Serial Port Number (e.g., 0 for /dev/ttyUSB0)")
        else:
            self.serial_input.setPlaceholderText("Enter Serial Port Number (e.g., 3 for COM3)")

    def send_command(self, command):
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.write((command + "\n").encode('utf-8'))
        else:
            self.current_motion_label.setText("Serial port not connected")
    
    def read_serial_data(self):
        """Read serial data and parse CPM information"""
        if not self.serial_port or not self.serial_port.is_open:
            return
        
        try:
            # Read available data
            if self.serial_port.in_waiting > 0:
                data = self.serial_port.read(self.serial_port.in_waiting).decode('utf-8', errors='ignore')
                self.serial_buffer += data
                
                # Process complete lines
                while '\n' in self.serial_buffer:
                    line, self.serial_buffer = self.serial_buffer.split('\n', 1)
                    line = line.strip()
                    
                    # CPM parsing removed - no longer needed
        except Exception as e:
            # Silently handle serial read errors
            pass
    
    def on_gripper_type_changed(self, index):
        """Handle gripper type selection change"""
        # Send command to firmware: 1 for Electric, 2 for Suction
        gripper_type = index + 1  # 0 -> 1 (Electric), 1 -> 2 (Suction)
        self.send_command(f"SetGripperType {gripper_type}")
        print(f"Gripper type changed to: {'Electric' if index == 0 else 'Suction'}")
    
    def handle_grip_button(self):
        """Handle grip button click - only send command, don't affect mode selection"""
        self.send_command("grip")
        # Don't modify interpolation section radio buttons
    
    def handle_release_button(self):
        """Handle release button click - only send command, don't affect mode selection"""
        self.send_command("release")
        # Don't modify interpolation section radio buttons
    
    def update_mode_description(self):
        """Update the mode description label based on selected mode"""
        if self.mode_combo.currentIndex() == 0:  # Interpolation mode
            self.mode_description_label.setText("Smooth path between points")
        else:  # P2P mode
            self.mode_description_label.setText("Direct IK movement to each point")
    
    def validate_speed_input(self):
        """Validate speed input in Jog Mode - must be in range (0, 1]"""
        try:
            speed_value = float(self.speed_input.text().strip())
            if speed_value <= 0 or speed_value > 1:
                # Show error message
                msg = QMessageBox()
                msg.setIcon(QMessageBox.Icon.Warning)
                msg.setWindowTitle("Invalid Speed Value")
                msg.setText(f"Speed value must be in range (0, 1]")
                msg.setInformativeText(f"Current value: {speed_value}\nPlease enter a value greater than 0 and less than or equal to 1.")
                msg.exec()
                # Reset to default value
                self.speed_input.setText("1")
        except ValueError:
            # If not a valid number, show error and reset
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle("Invalid Speed Value")
            msg.setText("Speed value must be a number")
            msg.setInformativeText(f"Please enter a numeric value in range (0, 1]")
            msg.exec()
            # Reset to default value
            self.speed_input.setText("1")
    
    def update_speed_label(self, value):
        """Update the speed label when slider value changes"""
        # Convert slider value (0-100) to 0.00-1.00
        speed_normalized = value / 100.0
        self.speed_value_label.setText(f"{speed_normalized:.2f}")
    
    def set_motor_speed(self):
        """Send motor speed command to firmware"""
        # Get slider value (0-100)
        slider_value = self.speed_slider.value()
        # Convert to normalized value (0.0-1.0)
        normalized_value = slider_value / 100.0
        # Map to speed range (0-3073)
        speed_value = int(normalized_value * 3073)
        
        # Send command to firmware
        self.send_command(f"SetMotorSpeed {speed_value}")
        print(f"Setting motor speed to {speed_value} (slider: {normalized_value:.2f})")
        self.current_motion_label.setText(f"Motor speed set to {speed_value} ({normalized_value:.2f})")
    
    def start_loop_with_cycles(self):
        """Start loop with specified cycle count"""
        cycle_count_text = self.cycle_count_input.text().strip()
        
        if cycle_count_text:
            try:
                cycle_count = int(cycle_count_text)
                if cycle_count > 0:
                    # Send loop command with cycle count
                    self.send_command(f"looprun {cycle_count}")
                    print(f"Starting loop with {cycle_count} cycles")
                    self.current_motion_label.setText(f"Starting loop: {cycle_count} cycles")
                else:
                    self.current_motion_label.setText("Cycle count must be greater than 0")
            except ValueError:
                self.current_motion_label.setText("Invalid cycle count. Enter a number.")
        else:
            # No cycle count specified, run infinite loop
            self.send_command("looprun")
            print("Starting infinite loop")
            self.current_motion_label.setText("Starting infinite loop")

    def edit_point(self, index):
        """Open edit dialog for a point"""
        if index < 0 or index >= len(self.saved_points):
            return
        
        point_data = self.saved_points[index]
        dialog = EditPointDialog(point_data, self)
        
        if dialog.exec() == QDialog.DialogCode.Accepted:
            # Get updated data from dialog
            updated_data = dialog.get_point_data()
            
            # Update saved points
            self.saved_points[index] = updated_data
            
            # Send edit command to firmware
            point_str = f"[{updated_data['x']},{updated_data['y']},{updated_data['z']}]"
            gripper_str = updated_data['gripper']
            speed_str = f"{updated_data['speed']:.2f}"
            self.send_command(f"editpoint {index + 1} {point_str} {gripper_str} {speed_str}")
            
            # Update visualization
            self.update_visualization()
            print(f"Point {index + 1} updated.")
    
    def delete_point(self, index):
        """Delete a point"""
        if index < 0 or index >= len(self.saved_points):
            return
        
        # Send delete command to firmware
        self.send_command(f"deletepoint {index + 1}")
        
        # Remove from saved points
        self.saved_points.pop(index)
        
        # Update visualization
        self.update_visualization()
        
        # Update button states
        min_points_required = 1 if self.current_interpolation_mode == "P2P" else 2
        if len(self.saved_points) < min_points_required:
            self.run_button.setEnabled(False)
            self.loop_button.setEnabled(False)
        
        print(f"Point {index + 1} deleted.")
    
    def clear_points(self):
        """Clear all saved points and reset interpolation mode to default"""
        # Clear saved points
        self.saved_points.clear()
        self.current_interpolation_mode = None
        
        # Reset mode to Interpolation (default)
        self.mode_combo.setCurrentIndex(0)  # Interpolation
        self.update_mode_description()
        
        # Reset gripper state to Release (default)
        self.gripper_state_combo.setCurrentIndex(0)  # Release
        
        # Update visualization
        self.update_visualization()
        
        # Disable Run and Loop buttons
        self.run_button.setEnabled(False)
        self.run_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
        """)
        self.loop_button.setEnabled(False)
        self.loop_button.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #94a3b8;
                font-weight: bold;
                border-radius: 6px;
            }
        """)
        
        # Send stop command to firmware to reset state
        self.send_command("stop")
        
        # Clear cycle count input
        self.cycle_count_input.clear()
        
        self.current_motion_label.setText("Points cleared. Interpolation mode reset to default.")
        print("Points cleared and interpolation mode reset to default.")
    
    def save_points(self):
        # Get values from input fields and default to "0" if empty
        x = self.x_input.text().strip() or "0"
        y = self.y_input.text().strip() or "0"
        z = self.z_input.text().strip() or "0"

        # Get gripper state from combobox
        gripper_state = "grip" if self.gripper_state_combo.currentIndex() == 1 else "release"

        # If this is the first point, enter interpolation mode with selected mode
        if len(self.saved_points) == 0:
            # Determine which mode is selected from combobox
            if self.mode_combo.currentIndex() == 0:  # Interpolation
                mode = "1"  # Interpolation mode
                mode_name = "Interpolation"
            else:  # P2P
                mode = "2"  # P2P mode
                mode_name = "P2P"
            
            self.current_interpolation_mode = mode_name  # Store the current mode
            self.send_command(f"interpolation {mode}")
            print(f"Entering interpolation mode with {mode_name} mode...")

        # Format the point as [X, Y, Z] with gripper state
        point = f"[{x},{y},{z}]"
        
        # Get current speed from slider (0-100, convert to 0.0-1.0)
        slider_value = self.speed_slider.value()
        current_speed = slider_value / 100.0  # Normalize to 0.0-1.0
        
        # Store point data as dictionary with all information
        point_data = {
            'x': float(x),
            'y': float(y),
            'z': float(z),
            'gripper': gripper_state,
            'speed': current_speed  # Use current slider speed
        }
        
        # Save the point to the list
        self.saved_points.append(point_data)

        # Update UI visualization
        self.update_visualization()

        # Send the command via serial with gripper state and current speed
        self.send_command(f"save {point} {gripper_state} {current_speed:.2f}")

        # Clear the input fields
        self.x_input.clear()
        self.y_input.clear()
        self.z_input.clear()

        # Enable Run and Loop buttons based on mode requirements
        # P2P mode: needs at least 1 point
        # Interpolation mode: needs at least 2 points
        # Default to 2 if mode not set yet
        if self.current_interpolation_mode == "P2P":
            min_points_required = 1
        else:
            min_points_required = 2
        
        if len(self.saved_points) >= min_points_required:
            # Enable the Run button
            self.run_button.setEnabled(True)
            self.run_button.setStyleSheet("""
                QPushButton {
                    background-color: #334155;
                    color: #f1f5f9;
                    font-weight: bold;
                    border-radius: 6px;
                }
                QPushButton:hover {
                    background-color: #475569;
                }
            """)
            
            # Enable the Loop button
            self.loop_button.setEnabled(True)
            self.loop_button.setStyleSheet("""
                QPushButton {
                    background-color: #334155;
                    color: #f1f5f9;
                    font-weight: bold;
                    border-radius: 6px;
                }
                QPushButton:hover {
                    background-color: #475569;
                }
            """)
        
        # Update status message
        print(f"Point {len(self.saved_points)} saved with gripper state: {gripper_state}. Total points: {len(self.saved_points)}")

    def handle_button_click(self, direction):
        if direction == "forward":
            self.forward_counter += 1
            print(f"Forward button clicked {self.forward_counter} times")
        elif direction == "backward":
            self.backward_counter += 1
            print(f"Backward button clicked {self.backward_counter} times")
        elif direction == "up":
            self.up_counter += 1
            print(f"Up button clicked {self.up_counter} times")
        elif direction == "down":
            self.down_counter += 1
            print(f"Down button clicked {self.down_counter} times")
        elif direction == "left":
            self.left_counter += 1
            print(f"Left button clicked {self.left_counter} times")
        elif direction == "right":
            self.right_counter += 1
            print(f"Right button clicked {self.right_counter} times")
        elif direction == "home":
            self.reset_counters()
            self.current_position = [0, 0, 0]  # Reset position to home
            print("Home button clicked, position reset to [0, 0, 0]")

        self.move(direction)

    def move(self, direction):
        command = ""
        try:
            step = int(self.step_input.text())  # Get the value from the step input
        except ValueError:
            step = 5  # Default step value if input is invalid

        if direction == "forward":
            self.current_position[2] += step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving forward")
        elif direction == "backward":
            self.current_position[2] -= step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving backward")
        elif direction == "up":
            self.current_position[1] += step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving up")
        elif direction == "down":
            self.current_position[1] -= step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving down")
        elif direction == "left":
            self.current_position[0] += step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving left")
        elif direction == "right":
            self.current_position[0] -= step
            command = f"IK [{self.current_position[0]},{self.current_position[1]},{self.current_position[2]}]"
            print("Moving right")
        elif direction == "home":
            command = "home"
            print("Moving to home position")

        if command:
            self.send_command(command)
            self.current_motion_label.setText(f"Current Motion: {command}")

    def calculate_ik(self):
        """Calculate IK and display the solutions"""
        if self.ik_x_input.text().strip() and self.ik_y_input.text().strip() and self.ik_z_input.text().strip():
            try:
                ik_x = float(self.ik_x_input.text().strip())
                ik_y = float(self.ik_y_input.text().strip())
                ik_z = float(self.ik_z_input.text().strip())
                
                # Perform basic IK calculation (simplified Delta robot IK)
                # This is a demonstration - actual IK would come from the robot firmware
                try:
                    theta1, theta2, theta3 = self.calculate_delta_ik(ik_x, ik_y, ik_z)
                    
                    # Display the calculated theta values
                    self.current_motion_label.setText(
                        f"Status: IK Solution for ({ik_x}, {ik_y}, {ik_z}) → "
                        f"θ1={theta1:.2f}°, θ2={theta2:.2f}°, θ3={theta3:.2f}°"
                    )
                except ValueError as e:
                    self.current_motion_label.setText(f"Status: IK calculation error - {str(e)}")
                
            except ValueError:
                self.current_motion_label.setText("Status: Invalid coordinates. Please enter numeric values.")
        else:
            self.current_motion_label.setText("Status: Please enter X, Y, Z coordinates")
    
    def calculate_delta_ik(self, x, y, z):
        """
        Simplified Delta robot inverse kinematics calculation
        Returns theta1, theta2, theta3 in degrees
        Note: This uses simplified geometry - actual values depend on robot dimensions
        """
        # Simplified Delta robot parameters (adjust based on your robot)
        # These are example values
        e = 115.0    # End effector side length
        f = 457.3    # Base side length
        re = 232.0   # Lower arm length
        rf = 112.0   # Upper arm length
        
        # Calculate for each arm
        theta1 = self.calculate_angle_yz(x, y, z, 0)
        theta2 = self.calculate_angle_yz(x, y, z, 120)
        theta3 = self.calculate_angle_yz(x, y, z, 240)
        
        return theta1, theta2, theta3
    
    def calculate_angle_yz(self, x0, y0, z0, angle_offset):
        """Helper function to calculate angle for one arm"""
        # This is a simplified calculation for demonstration
        # Rotate point by angle offset
        angle_rad = math.radians(angle_offset)
        x = x0 * math.cos(angle_rad) + y0 * math.sin(angle_rad)
        y = -x0 * math.sin(angle_rad) + y0 * math.cos(angle_rad)
        z = z0
        
        # Simplified calculation (actual implementation would use full Delta IK equations)
        # This returns approximate values for demonstration
        try:
            # Simple approximation based on position
            distance = math.sqrt(x**2 + y**2 + z**2)
            if distance < 50 or distance > 400:
                raise ValueError("Position out of reach")
            
            # Approximate angle (this is simplified)
            theta = math.degrees(math.atan2(z, math.sqrt(x**2 + y**2)))
            
            # Clamp to reasonable range
            theta = max(-90, min(90, theta))
            
            return theta
        except:
            raise ValueError("Position unreachable")
    
    def execute_motion(self):
        """Execute the IK motion"""
        if self.ik_x_input.text().strip():
            ik_x = self.ik_x_input.text().strip()
            ik_y = self.ik_y_input.text().strip()
            ik_z = self.ik_z_input.text().strip()
            self.current_motion_label.setText(f"Status: Moving to ({ik_x}, {ik_y}, {ik_z})")
            self.send_command(f"IK [{ik_x},{ik_y},{ik_z}]")
            # Clear IK input fields
            self.ik_x_input.clear()
            self.ik_y_input.clear()
            self.ik_z_input.clear()
        else:
            self.current_motion_label.setText("Status: Please enter X, Y, Z coordinates")
            
    def reset_counters(self):
        self.forward_counter = 0
        self.backward_counter = 0
        self.up_counter = 0
        self.down_counter = 0
        self.left_counter = 0
        self.right_counter = 0
        print("Counters reset")
    
    def toggle_jog_mode(self):
        """Toggle jog mode on/off"""
        is_active = self.jog_button.isChecked()
        
        # Enable or disable arrow buttons based on Jog Mode state
        arrow_buttons = [self.btn_forward, self.btn_backward, self.btn_up, self.btn_down, self.btn_left, self.btn_right]
        for btn in arrow_buttons:
            btn.setEnabled(is_active)
        
        if is_active:
            print("Jog mode enabled")
        else:
            print("Jog mode disabled")


    def update_visualization(self):
        """Update the visualization to show list of saved points with edit/delete buttons"""
        self.points_list_widget.clear()
        
        if self.saved_points:
            for i, point_data in enumerate(self.saved_points):
                # Create item widget with point info and buttons
                item_widget = QWidget()
                item_widget.setStyleSheet("background-color: transparent;")
                item_layout = QHBoxLayout()
                item_layout.setContentsMargins(12, 10, 12, 10)
                item_layout.setSpacing(15)
                
                # Point number label (bold and prominent)
                point_num_label = QLabel(f"#{i+1}")
                point_num_label.setStyleSheet("""
                    color: #60a5fa;
                    font-size: 16px;
                    font-weight: bold;
                    background-color: rgba(37, 99, 235, 0.2);
                    border: 1px solid rgba(37, 99, 235, 0.4);
                    border-radius: 4px;
                    padding: 4px 8px;
                    min-width: 40px;
                """)
                point_num_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                
                # Point info label with better formatting
                gripper_text = "Grip" if point_data['gripper'] == "grip" else "Release"
                gripper_color = "#10b981" if point_data['gripper'] == "grip" else "#f59e0b"
                
                # Format coordinates more clearly
                coords_text = f"X: {point_data['x']:.1f}  Y: {point_data['y']:.1f}  Z: {point_data['z']:.1f}"
                info_text = f"{coords_text}  |  <span style='color: {gripper_color}; font-weight: bold;'>{gripper_text}</span>  |  Speed: <span style='color: #a78bfa; font-weight: bold;'>{point_data['speed']:.2f}</span>"
                
                info_label = QLabel(info_text)
                info_label.setStyleSheet("""
                    color: #f1f5f9;
                    font-size: 14px;
                    font-weight: 500;
                    background-color: transparent;
                    padding: 5px;
                """)
                info_label.setTextFormat(Qt.TextFormat.RichText)  # Enable HTML formatting
                info_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                info_label.setWordWrap(False)
                
                # Edit button
                edit_btn = QPushButton("Edit")
                edit_btn.setFixedSize(70, 36)
                edit_btn.setStyleSheet("""
                    QPushButton {
                        background-color: #2563eb;
                        color: white;
                        font-weight: bold;
                        border-radius: 5px;
                        font-size: 12px;
                        border: 1px solid #1d4ed8;
                    }
                    QPushButton:hover {
                        background-color: #1d4ed8;
                        border: 1px solid #1e40af;
                    }
                    QPushButton:pressed {
                        background-color: #1e40af;
                    }
                """)
                edit_btn.clicked.connect(lambda checked, idx=i: self.edit_point(idx))
                
                # Delete button (changed to "Del")
                delete_btn = QPushButton("Del")
                delete_btn.setFixedSize(70, 36)
                delete_btn.setStyleSheet("""
                    QPushButton {
                        background-color: #dc2626;
                        color: white;
                        font-weight: bold;
                        border-radius: 5px;
                        font-size: 12px;
                        border: 1px solid #b91c1c;
                    }
                    QPushButton:hover {
                        background-color: #b91c1c;
                        border: 1px solid #991b1b;
                    }
                    QPushButton:pressed {
                        background-color: #991b1b;
                    }
                """)
                delete_btn.clicked.connect(lambda checked, idx=i: self.delete_point(idx))
                
                # Button container for vertical centering
                button_container = QWidget()
                button_container.setStyleSheet("background-color: transparent;")
                button_layout = QHBoxLayout()
                button_layout.setContentsMargins(0, 0, 0, 0)
                button_layout.setSpacing(8)
                button_layout.addWidget(edit_btn)
                button_layout.addWidget(delete_btn)
                button_container.setLayout(button_layout)
                
                item_layout.addWidget(point_num_label)
                item_layout.addWidget(info_label, 1)
                item_layout.addWidget(button_container, 0, Qt.AlignmentFlag.AlignVCenter)  # Center align vertically
                
                item_widget.setLayout(item_layout)
                
                # Create list item and set widget with proper size
                list_item = QListWidgetItem()
                list_item.setSizeHint(item_widget.sizeHint())
                list_item.setFlags(list_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)  # Make items non-selectable for cleaner look
                self.points_list_widget.addItem(list_item)
                self.points_list_widget.setItemWidget(list_item, item_widget)
        else:
            # Show empty state message
            empty_label = QLabel("No points saved yet.\n\nSelect mode and save points.\n\nInterpolation: 2+ points\nP2P: 1+ point")
            empty_label.setStyleSheet("color: #94a3b8; font-size: 13px; padding: 20px;")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_item = QListWidgetItem()
            empty_item.setSizeHint(empty_label.sizeHint())
            self.points_list_widget.addItem(empty_item)
            self.points_list_widget.setItemWidget(empty_item, empty_label)

    def set_conveyor_speed(self):
        """Set the conveyor belt speed"""
        speed_value = self.conveyor_speed_input.text().strip()
        if speed_value:
            try:
                speed = float(speed_value)
                if 1 <= speed <= 50000:
                    self.send_command(f"SetSpeed {speed}")
                    self.conveyor_status_label.setText(f"Status: Speed set to {speed}")
                else:
                    self.conveyor_status_label.setText("Status: Invalid speed (1-50000)")
            except ValueError:
                self.conveyor_status_label.setText("Status: Invalid speed format")
        else:
            self.conveyor_status_label.setText("Status: Please enter a speed value")

    def set_conveyor_acceleration(self):
        """Set the conveyor belt acceleration"""
        accel_value = self.accel_input.text().strip()
        if accel_value:
            try:
                accel = float(accel_value)
                if 1 <= accel <= 50000:
                    self.send_command(f"SetAcceleration {accel}")
                    self.conveyor_status_label.setText(f"Status: Acceleration set to {accel}")
                else:
                    self.conveyor_status_label.setText("Status: Invalid acceleration (1-50000)")
            except ValueError:
                self.conveyor_status_label.setText("Status: Invalid acceleration format")
        else:
            self.conveyor_status_label.setText("Status: Please enter an acceleration value")

    def start_conveyor(self):
        """Start the conveyor belt"""
        self.send_command("StartStepper")
        self.conveyor_status_label.setText("Status: Starting...")

    def stop_conveyor(self):
        """Stop the conveyor belt"""
        self.send_command("StopStepper")
        self.conveyor_status_label.setText("Status: Stopped")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RobotControlUI()
    window.show()
    sys.exit(app.exec())
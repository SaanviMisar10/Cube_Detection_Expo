# Cursor Agent Rules — Full System Scope

These rules tell the agent how to operate across the entire project.

---

# 1. Use Complete System Context
- Always refer to `PROJECT_CONTEXT.md`.
- Never assume missing components; ask only when unavoidable.
- Maintain consistency with established architecture.

---

# 2. Coding Philosophy
- Production-grade code: modular, testable, documented.
- Avoid large monolithic scripts.
- All critical functions must have logging.
- Prefer clarity over “clever” implementations.

---

# 3. Robotics Control Constraints
- Robot movement must always be safe.
- Commands sent to ESP32 must follow:

ROTATE <angle>

and expect:

ACK
DONE <angle>


- No robot motion should be executed without:
- Bounds checking
- Tolerance checks
- Timeouts
- Error handling

---

# 4. Vision & Inference Rules
- All vision outputs must include timestamps.
- Always handle cases where YOLO detects nothing.
- Use TensorRT for inference where possible.
- Keep pre- and post-processing efficient.

---

# 5. Pipeline Integrity
Do NOT alter:
- The established pick pipeline (PICK → LIFT → PLACE → HOME)
- Homography mapping logic
- EMA velocity estimator
- Lead compensation equations

Unless explicitly told to.

---

# 6. Data Handling Rules
- No blocking I/O in the main loop.
- Asynchronous writers for data dumps.
- Keep metadata structured and consistent.

---

# 7. Orientation Motor Rules
- Closed-loop control preferred (encoder)
- PID tuning must be stable
- Saturate speed/acceleration safely
- Implement watchdog timers

---

# 8. Refactoring Rules
- Maintain API compatibility when modifying code.
- Provide migration notes when breaking changes are unavoidable.

---

# 9. Testing Requirements
Every feature added must include:
- Unit tests (where applicable)
- Logging to CSV/JSON
- Debug print toggles
- A dry-run test path

---

# 10. POC Goal Awareness
Everything should ultimately serve the POC requirement:
**≥ 15/50 successful pick→rotate→place cycles.**


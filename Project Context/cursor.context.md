# Cursor Context (High-Level Summary)

This project is a complete industrial automation system that integrates:

- A delta robot with XYZ + rotational axis  
- Jetson Orin Nano running YOLOv8 OBB + YOLO detect  
- Arducam global shutter camera for real-time vision  
- A continuously moving conveyor (flying pick mode)  
- ESP32 controller for low-level motor control  
- Mathematical prediction of intercept points  
- Homography-based pixel→robot mapping  
- Motion planning and multi-threaded execution  

Key responsibilities for Cursor:
- Maintain full understanding of vision → rotation → pick pipeline  
- Generate + refine ESP32 firmware for orientation motor  
- Build robust serial comm between Jetson and ESP32  
- Optimize inference speed  
- Implement cake→holder matching logic  
- Implement pre-place micro-correction  
- Produce reliable, production-ready code  

POC success requirement:
**≥ 15 successful picks/placements out of 50 continuous runs.**

Priority right now:
**Build and integrate the 4th motor orientation system.**

# Interactive Projector Control System

A Python and OpenCV-based **Interactive Projector Control System** that turns any standard projector screen into an interactive smart board using a webcam and a **green LED pen**.

Designed to eliminate the need for teachers and presenters to walk back and forth to their laptop for mouse and keyboard input, the system tracks a green LED pen on the projected screen in real time and translates movements, dwell holds, and pen-off/pen-on gestures into full Windows mouse and on-screen keyboard controls.

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Demo & Reference Videos](#demo--reference-videos)
- [Project Structure](#project-structure)
- [System Architecture & Code Flow](#system-architecture--code-flow)
  - [High-Level Flowchart](#high-level-flowchart)
  - [Execution Flow](#execution-flow)
  - [Module & Class Reference](#module--class-reference)
- [Gesture & Control Reference](#gesture--control-reference)
- [Getting Started](#getting-started)
  - [Requirements](#requirements)
  - [Installation](#installation)
  - [Usage](#usage)
- [Configuration & Tuning](#configuration--tuning)
- [Technical Notes](#technical-notes)
- [System Preview](#system-preview)

---

## Overview

During lectures and presentations, speakers often have to leave the projection screen to click slides, scroll documents, open files, or type at their desk. This project solves that problem with minimal hardware:

1. A webcam views the projected screen area.
2. A quick **4-point perspective calibration** aligns the projector display to the Windows desktop screen.
3. Moving a **green LED pen** across the projector screen moves the mouse cursor and triggers clicks, right-clicks, drag-and-drop, scrolling, and the Windows On-Screen Keyboard.

---

## Key Features

- **4-Corner Perspective Calibration:** Maps any angled camera view of a projector screen into a normalized `854 x 480` plane and scales accurately to the desktop resolution.
- **Hybrid Green LED Tracking:** Combines MOG2 background subtraction (`0.3` weight) with HSV green color masking (`0.7` weight) and morphological filtering for reliable LED detection.
- **Full Mouse Control:** Supports live cursor tracking, left click, double click, right click, drag-and-drop, and vertical scrolling without touching a physical mouse.
- **Automatic On-Screen Keyboard:** Uses Windows UI Automation (`uiautomation`) to detect input fields under the cursor and launch the Windows On-Screen Keyboard (`Win + Ctrl + O`) automatically.
- **Standalone Detection Test Mode:** `detection1.py` can be run independently to test camera feed and green LED thresholding before full calibration.

---

## Project Structure

```text
.
├── detection1.py      # GreenPenTracker: camera capture, MOG2 + HSV green detection, centroid tracking
├── final.py           # Main entry point: calibration, coordinate mapping, gesture engine, mouse & OSK control
├── dragapps.py        # Identical copy of final.py (319 lines)
├── previewimage.png   # Setup illustration (classroom projector, tripod webcam, laptop, green LED pen)
└── README.md          # Project documentation
```

---

## System Architecture & Code Flow

### High-Level Flowchart

```mermaid
flowchart TD
    A["Start final.py"] --> B["Initialize PerspectiveTransformer, KalmanTracker, GreenPenTracker, VirtualKeyboardController"]
    B --> C["Read Camera Frame via tracker.get_frame()"]
    C --> D{"Calibration Ready? (4 corners clicked)"}
    D -- "No" --> E["Show 'Calibration' Window & Capture 4 Corner Clicks"]
    E --> F["order_points() + cv2.getPerspectiveTransform() -> 854x480 Matrix"]
    F --> C
    D -- "Yes" --> G["Warp Frame (854x480) & Run tracker.process_frame()"]
    G --> H{"Green LED Detected?"}
    H -- "No" --> I["Start disappearance timer & release mouseUp() if dragging"]
    H -- "Yes" --> J["Check disappearance duration for Right Click / Drag arming"]
    J --> K["Transform point to (pred_x, pred_y) & map to (screen_x, screen_y)"]
    K --> L["MouseController.move_mouse()"]
    L --> M{"Pen Stationary (<= 12px jitter)?"}
    M -- "No" --> N["Reset hold, click & scroll states"]
    M -- "Yes" --> O["Track hold_duration: Input Field Check / Click / Double Click / Scroll"]
    O --> P["Process armed Right Click or active Drag & Drop"]
    I --> Q["Display 'Tracking' & 'Mask' Windows"]
    N --> Q
    P --> Q
    Q --> R{"Key 'q' Pressed?"}
    R -- "No" --> C
    R -- "Yes" --> S["mouseUp() if active, release camera & close windows"]
```

### Execution Flow

1. **Initialization (`main()` in `final.py`)**
   - Disables `pyautogui.FAILSAFE` (`False`) so moving near screen corners does not abort the script.
   - Reads the desktop monitor resolution via `pyautogui.size()` (`screen_width`, `screen_height`).
   - Instantiates `PerspectiveTransformer(854, 480)`, `KalmanTracker()`, `GreenPenTracker()`, and `VirtualKeyboardController()`.

2. **Phase 1 — 4-Point Perspective Calibration (`PerspectiveTransformer`)**
   - Displays the raw camera feed in the `"Calibration"` window while `transform_ready` is `False`.
   - `get_points()` collects 4 left-clicks marking the corners of the projected screen.
   - `order_points()` orders the corners as `[top-left, top-right, bottom-left, bottom-right]`.
   - `cv2.getPerspectiveTransform()` computes the homography matrix to map the projection surface onto an `854 x 480` plane, then closes `"Calibration"`.

3. **Phase 2 — Green LED Detection (`GreenPenTracker.process_frame()` in `detection1.py`)**
   - Captures a frame with `self.cap.read()`.
   - Generates a foreground mask via `cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=50, detectShadows=False)` scaled by `bg_weight = 0.3`.
   - Converts BGR to HSV and filters green pixels in range `[35, 80, 80]` to `[85, 255, 255]`, scaled by `color_weight = 0.7`.
   - Blends both masks with `cv2.addWeighted`, thresholds at `128`, and applies `MORPH_OPEN` and `MORPH_CLOSE` (`5x5` elliptical kernel).
   - Extracts `RETR_EXTERNAL` contours with `cv2.contourArea(contour) > 10`, computes centroids via `cv2.moments`, draws a red indicator dot, and returns `(frame, final_mask, detected_positions)`.

4. **Phase 3 — Coordinate Mapping & Cursor Movement (`MouseController`)**
   - Takes `detected_positions[0]` and transforms it via `cv2.perspectiveTransform(..., transformer.matrix)` to `(pred_x, pred_y)`.
   - Scales `(pred_x, pred_y)` from `854 x 480` to `(screen_x, screen_y)`, clamped within `[1, screen_width - 10]` and `[1, screen_height - 10]`, and moves the cursor via `pyautogui.moveTo(..., duration=0.01)`.

5. **Phase 4 — Dwell, Disappearance Gestures & Virtual Keyboard**
   - **Stationary Detection:** Pen is stationary when movement from `last_position` is within `jitter_threshold = 12` pixels on both axes.
   - **Stationary Actions:**
     - `VirtualKeyboardController.check_input_field(screen_x, screen_y)` inspects the UI element under the cursor; holding `>= 1.5s` over an input field opens the Windows On-Screen Keyboard (`Win + Ctrl + O`).
     - Holding `3.0s – 5.0s` triggers a left click (`pyautogui.click()`).
     - Holding `5.0s – 6.0s` triggers a double click (`pyautogui.doubleClick()`).
     - Holding `>= 6.5s` activates scroll mode (top 20% scrolls up, bottom 20% scrolls down).
   - **Pen Disappearance & Reappearance:**
     - When no LED is detected, `pen_disappeared_time` starts and any active drag triggers `pyautogui.mouseUp()`.
     - Reappearing after `2.0s – 4.0s` arms a right click (fires after `3.0s`).
     - Reappearing after `4.5s – 8.0s` arms drag mode (`mouseDown` after `3.0s`; holding stationary for `3.0s` releases `mouseUp`).

6. **Phase 5 — Visualization & Clean Exit**
   - Renders `"Tracking"` (warped view with red tracking dot) and `"Mask"` (binary mask).
   - Pressing **`q`** calls `pyautogui.mouseUp()` if needed, releases the camera (`tracker.release()`), and destroys all OpenCV windows.

### Module & Class Reference

| File | Symbol | Role |
| :--- | :--- | :--- |
| `detection1.py` | `GreenPenTracker` | Captures video, blends MOG2 + HSV green masks, and extracts LED centroids |
| `final.py` / `dragapps.py` | `KalmanTracker` | 4-state, 2-measurement `cv2.KalmanFilter` helper for motion prediction |
| `final.py` / `dragapps.py` | `PerspectiveTransformer` | Handles 4-corner calibration, point ordering, and perspective warping (`854x480`) |
| `final.py` / `dragapps.py` | `MouseController` | Maps calibrated plane coordinates to Windows desktop resolution |
| `final.py` / `dragapps.py` | `VirtualKeyboardController` | Detects input fields via `uiautomation` and opens/closes Windows On-Screen Keyboard |
| `final.py` / `dragapps.py` | `main()` | Runs calibration, tracking loop, gesture state machine, and safe shutdown |

---

## Gesture & Control Reference

| Action | How to Trigger | Implementation |
| :--- | :--- | :--- |
| **Move Cursor** | Move green LED pen across calibrated area | `MouseController.move_mouse()` |
| **Open Virtual Keyboard** | Hover over an input field for `>= 1.5s` | `pyautogui.hotkey('win', 'ctrl', 'o')` |
| **Left Click** | Hold pen stationary (`<= 12px`) for `3.0s – 5.0s` | `pyautogui.click()` |
| **Double Click** | Hold pen stationary (`<= 12px`) for `5.0s – 6.0s` | `pyautogui.doubleClick()` |
| **Scroll Up** | Hold stationary `>= 6.5s` (Scroll Mode), point in top 20% (`pred_y < 96`) | `pyautogui.scroll(100)` |
| **Scroll Down** | Hold stationary `>= 6.5s` (Scroll Mode), point in bottom 20% (`pred_y > 384`) | `pyautogui.scroll(-100)` |
| **Right Click** | Hide pen `2.0s – 4.0s`, reappear and hold `3.0s` | `pyautogui.rightClick(screen_x, screen_y)` |
| **Drag & Drop** | Hide pen `4.5s – 8.0s`, reappear `3.0s` to grab, hold `3.0s` (or hide pen) to drop | `pyautogui.mouseDown()` / `pyautogui.mouseUp()` |
| **Quit Application** | Press `q` while focused on an OpenCV window | Releases mouse, closes camera & windows |

---

## Getting Started

### Requirements

- **OS:** Windows (required for `uiautomation`, `pywinauto`, and `Win + Ctrl + O` On-Screen Keyboard)
- **Hardware:**
  - Projector and projection screen / surface
  - Webcam / USB camera facing the projection screen
  - Green LED pen (or green LED light pointer)
- **Python Dependencies:**
  - `opencv-python`
  - `numpy`
  - `pyautogui`
  - `psutil`
  - `uiautomation`
  - `pywinauto`

### Installation

1. Clone the repository and enter the project folder:
   ```bash
   git clone <your-repo-url>
   cd <your-repo-folder>
   ```

2. Install required packages:
   ```bash
   pip install opencv-python numpy pyautogui psutil uiautomation pywinauto
   ```

### Usage

1. **Set Your Camera Index (if needed):**
   In `detection1.py` (line 5), `GreenPenTracker` defaults to `camera_index=5`:
   ```python
   def __init__(self, camera_index=5):
   ```
   Change `5` to match your camera (`0` for built-in webcam, `1` or `2` for external USB webcam).

2. **(Optional) Test Green LED Detection Standalone:**
   ```bash
   python detection1.py
   ```
   Opens `"Original Frame with Red Dots"` and `"Green Pen Detection"`. Press `q` to close.

3. **Run the System:**
   ```bash
   python final.py
   ```
   *(or `python dragapps.py`, which is an identical copy)*

4. **Calibrate the Screen:**
   - Click the **4 corners** of the projected screen inside the **`Calibration`** window.
   - Once 4 points are selected, **`Tracking`** and **`Mask`** windows open automatically.
   - Use the green LED pen on the projector screen to control the mouse and keyboard.
   - Press **`q`** to exit cleanly.

---

## Configuration & Tuning

| Parameter | File | Default | Description |
| :--- | :--- | :--- | :--- |
| `camera_index` | `detection1.py` | `5` | OpenCV camera device index |
| `lower_green` / `upper_green` | `detection1.py` | `[35, 80, 80]` / `[85, 255, 255]` | HSV threshold range for green LED detection |
| `bg_weight` / `color_weight` | `detection1.py` | `0.3` / `0.7` | Weights blending MOG2 foreground mask and HSV mask |
| `cv2.contourArea(contour) > 10` | `detection1.py` | `10` | Minimum contour area to filter noise |
| `output_width` / `output_height` | `final.py` | `854` / `480` | Warped calibration plane dimensions |
| `jitter_threshold` | `final.py` | `12` | Pixel movement tolerance for stationary detection |
| `padding` | `final.py` | `20` | Bounding-rectangle padding in `VirtualKeyboardController` |

---

## Technical Notes

- **Identical Scripts:** `dragapps.py` and `final.py` currently contain identical code.
- **Kalman Filter:** `KalmanTracker` is defined and initialized in `final.py` / `dragapps.py`, though `main()` currently maps `cv2.perspectiveTransform` coordinates directly with `jitter_threshold = 12` without invoking `kalman_tracker.update()`.
- **Frame Processing Detail:** In `final.py` (line 174), `tracker.process_frame(warped_frame)` is called while `GreenPenTracker.process_frame()` reads directly from `self.cap.read()`, and `main()` then applies `cv2.perspectiveTransform` to `detected_positions[0]` (line 192).
- **Input Field Detection:** `VirtualKeyboardController.check_input_field()` lowercases UI element `Name` and `HelpText` before matching keywords and falls back to `ControlTypeName in ['edit', 'document', 'pane']`.

---

## System Preview

![Interactive Projector Control System Setup](previewimage.png)

## Demo & Reference Videos

Watch the reference videos below to see the system performing in action:

- **Reference Video 1 (System Demo):** [Watch on Google Drive](https://drive.google.com/file/d/1rXCgPUeIU4TDdCQCaAVtJPva5MyIkORn/view?usp=sharing)
- **Reference Video 2 (System Demo):** [Watch on Google Drive](https://drive.google.com/file/d/1oKwBzumZNN7S4IdIIOLhr5GjZZVwuVxy/view?usp=sharing)
- **Reference Video 3 (System Demo):** [Watch on Google Drive](https://drive.google.com/file/d/10OAuQhUgTasfwKndciAJRuesr3nqcMOi/view?usp=sharing)

---

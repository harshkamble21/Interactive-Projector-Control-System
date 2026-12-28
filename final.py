# 🧠 Import section
import cv2
import numpy as np
import pyautogui
import time
import psutil
import uiautomation as auto  # 👈 NEW
import subprocess
from pywinauto.application import Application
from detection1 import GreenPenTracker
import os

screen_width, screen_height = pyautogui.size()

# 🌀 Kalman Tracker class
class KalmanTracker:
    def __init__(self):
        self.kalman = cv2.KalmanFilter(4, 2)
        self.kalman.measurementMatrix = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], np.float32)
        self.kalman.transitionMatrix = np.array([[1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0], [0, 0, 0, 1]], np.float32)
        self.kalman.processNoiseCov = np.eye(4, dtype=np.float32) * 0.03

    def update(self, x, y):
        measured = np.array([[np.float32(x)], [np.float32(y)]])
        self.kalman.correct(measured)
        prediction = self.kalman.predict()
        return int(prediction[0, 0]), int(prediction[1, 0])

# 🔄 Perspective Transformer
class PerspectiveTransformer:
    def __init__(self, output_width=854, output_height=480):
        self.points = []
        self.transform_ready = False
        self.matrix = None
        self.output_width = output_width
        self.output_height = output_height
        

    def order_points(self, pts):
        pts = np.array(pts, dtype="float32")
        sum_pts = pts.sum(axis=1)
        diff_pts = np.diff(pts, axis=1)
        ordered = np.zeros((4, 2), dtype="float32")
        ordered[0] = pts[np.argmin(sum_pts)]  # Top-left
        ordered[1] = pts[np.argmin(diff_pts)]  # Top-right
        ordered[2] = pts[np.argmax(diff_pts)]  # Bottom-left
        ordered[3] = pts[np.argmax(sum_pts)]  # Bottom-right
        return ordered

    def get_points(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and not self.transform_ready:
            self.points.append((x, y))
            print(f"\U0001F4CD Point {len(self.points)}: {x}, {y}")
            if len(self.points) == 4:
                print("✅ Four points selected. Computing perspective transform...")
                pts1 = self.order_points(np.array(self.points))
                pts2 = np.array([[0, 0], [self.output_width, 0],
                                 [0, self.output_height], [self.output_width, self.output_height]], dtype="float32")
                self.matrix = cv2.getPerspectiveTransform(pts1, pts2)
                self.transform_ready = True
                cv2.destroyWindow("Calibration")

    def apply_transform(self, frame):
        if self.matrix is not None:
            return cv2.warpPerspective(frame, self.matrix, (self.output_width, self.output_height), flags=cv2.INTER_CUBIC)
        return frame

# 🖱 Mouse controller
class MouseController:
    @staticmethod
    def move_mouse(x, y, output_width, output_height):
        mapped_x = max(1, min(int((x / output_width) * screen_width), screen_width - 10))
        mapped_y = max(1, min(int((y / output_height) * screen_height), screen_height - 10))
        pyautogui.moveTo(mapped_x, mapped_y, duration=0.01)

# 🧠 Virtual Keyboard Handler
class VirtualKeyboardController:
    def __init__(self):
        self.open_keyboard11 = False
        self.keyboard_open_time = None
        self.hover_start_time = None
        self.padding = 20 

    

    
    def check_input_field(self, x, y):
        element = auto.ControlFromPoint(x, y)
        if element:
            name = element.Name.lower() if element.Name else ""
            help_text = element.HelpText.lower() if element.HelpText else ""
            control_type = element.ControlTypeName

            keywords = ['search', 'type', 'Ask Anything', 'find', 'Search Google or type a URL']

            if any(keyword in name for keyword in keywords) or any(keyword in help_text for keyword in keywords):
                return True

            # Optional fallback to general input controls
            if control_type in ['edit', 'document', 'pane']:
                return True

        return False
    def is_pen_near_key(self, key_element, pen_x, pen_y):
        rect = key_element.BoundingRectangle
        if rect:
            return (
                rect.left - self.padding <= pen_x <= rect.right + self.padding and
                rect.top - self.padding <= pen_y <= rect.bottom + self.padding
            )
        return False


    def open_keyboard(self):
        if not self.open_keyboard11:
            pyautogui.hotkey('win', 'ctrl', 'o')  # open OSK
            self.open_keyboard11 = True
            self.keyboard_open_time = time.time()
            print("⌨️ Virtual keyboard opened")

    def close_virtual_keyboard(self):
        try:
            osk = auto.WindowControl(searchDepth=1, Name='On-Screen Keyboard')
            if osk.Exists(0):  # Check immediately if it exists
                osk.SetActive()
                osk.Close()
                print("✅ Virtual Keyboard closed safely.")
            else:
                print("⌛ OSK not found — maybe it's already closed.")
        except Exception as e:
            print(f"⚠️ Error closing virtual keyboard: {e}")
        finally:
            self.open_keyboard11 = False
            self.hover_start_time = None

# 🎯 Main function
def main():
    pyautogui.FAILSAFE = False
    transformer = PerspectiveTransformer()
    kalman_tracker = KalmanTracker()
    tracker = GreenPenTracker()
    vk_controller = VirtualKeyboardController()

    # State variables
    pen_is_down = False
    hold_start_time = None
    jitter_threshold = 12
    last_position = None
    pen_disappeared_time = None

    drag_mode = False
    drag_start_time = None
    drag_hold_start_time = None


    normal_mode_click_done = False
    normal_mode_dbclick_done = False
    right_click_pending = False
    right_click_start = None
    scroll_mode = False
    pen_has_been_seen=False
    
    while True:
        frame = tracker.get_frame()
        if frame is None:
            time.sleep(0.01)
            continue

        if not transformer.transform_ready:
            cv2.imshow("Calibration", frame)
            cv2.setMouseCallback("Calibration", transformer.get_points)
        else:
            warped_frame = transformer.apply_transform(frame)
            processed_frame, final_mask, detected_positions = tracker.process_frame(warped_frame)

            if detected_positions:
                pen_has_been_seen=True
                if pen_disappeared_time:
                    disappeared_duration = time.time() - pen_disappeared_time
                    if 2 <= disappeared_duration <= 4:
                        right_click_pending = True
                        right_click_start = time.time()
                        print("⏱ Right click armed (pen reappeared)")
                    if 4.5 <= disappeared_duration <= 8:
                        drag_mode = True
                        drag_start_time = time.time()
                        print("⏱ Drag mode armed (pen reappeared)")
                    pen_disappeared_time = None

                current_region = detected_positions[0]
                detected_point = np.array([[current_region]], dtype=np.float32)
                transformed_point = cv2.perspectiveTransform(detected_point, transformer.matrix)
                pred_x, pred_y = int(transformed_point[0][0][0]), int(transformed_point[0][0][1])
                screen_x = int((pred_x / transformer.output_width) * screen_width)
                screen_y = int((pred_y / transformer.output_height) * screen_height)

                MouseController.move_mouse(pred_x, pred_y, transformer.output_width, transformer.output_height)
                
                cv2.circle(warped_frame, (pred_x, pred_y), 5, (0, 0, 255), -1)

                stationary = last_position and \
                             abs(pred_x - last_position[0]) <= jitter_threshold and \
                             abs(pred_y - last_position[1]) <= jitter_threshold

                if stationary:
                    if hold_start_time is None:
                        hold_start_time = time.time()
                        normal_mode_click_done = False
                        print(f"⏱ Hold timer started at ({pred_x}, {pred_y})")

                    hold_duration = time.time() - hold_start_time
                    print(f"⏱ Hold duration: {hold_duration:.1f}s")

                    # Virtual Keyboard Detection
                    if vk_controller.check_input_field(screen_x, screen_y):
                        if hold_duration >= 1.5 and not vk_controller.open_keyboard11:
                            vk_controller.open_keyboard()
                    if vk_controller.open_keyboard11 and pen_disappeared_time:
                        disappeared_duration = time.time() - pen_disappeared_time
                        if disappeared_duration > 3.0:  # Close after 3 seconds of disappearance
                            vk_controller.close_virtual_keyboard()

                    if hold_duration >= 6.5:
                        if not scroll_mode:
                            scroll_mode = True
                            print("🌀 SCROLL MODE ACTIVATED")

                    if scroll_mode:
                        top_threshold = int(transformer.output_height * 0.2)
                        bottom_threshold = int(transformer.output_height * 0.8)
                        if pred_y < top_threshold:
                            pyautogui.scroll(100)
                            time.sleep(0.1)
                            print("🔼 Scrolling UP")
                        elif pred_y > bottom_threshold:
                            pyautogui.scroll(-100)
                            time.sleep(0.1)
                            print("🔽 Scrolling DOWN")
                    elif 5 <= hold_duration < 6:
                        pyautogui.moveRel(2, 0, duration=0.01)
                        pyautogui.moveRel(-2, 0, duration=0.01)
                        pyautogui.doubleClick()
                        normal_mode_dbclick_done = True
                        print("🖱️ Double Click Triggered!")
                    elif 3 <= hold_duration < 5 and not normal_mode_click_done:
                        pyautogui.click()
                        normal_mode_click_done = True
                        print("🖱️ Left Click Triggered!")
                else:
                    hold_start_time = None
                    normal_mode_click_done = False
                    normal_mode_dbclick_done = False
                    scroll_mode = False
                    vk_controller.hover_start_time = None

                if right_click_pending and (time.time() - right_click_start >= 3):
                    pyautogui.rightClick(screen_x, screen_y)
                    right_click_pending = False
                    right_click_start = None
                    print("🖱 RIGHT CLICK (reappear + 3s hold)")
                if drag_mode and (time.time() - drag_start_time >= 3) and not pen_is_down:
                    pyautogui.mouseDown(screen_x, screen_y)
                    pen_is_down = True
                    drag_hold_start_time = time.time()
                    print("🖌 DRAG STARTED (mouseDown)")

                if pen_is_down and drag_mode:
                    MouseController.move_mouse(pred_x, pred_y, transformer.output_width, transformer.output_height)

                    stationary_drag = last_position and \
                        abs(pred_x - last_position[0]) <= jitter_threshold and \
                        abs(pred_y - last_position[1]) <= jitter_threshold

                    if stationary_drag:
                        if drag_hold_start_time and time.time() - drag_hold_start_time >= 3:
                            pyautogui.mouseUp()
                            pen_is_down = False
                            drag_mode = False
                            drag_start_time = None
                            drag_hold_start_time = None
                            print("🖐 DRAG ENDED (mouseUp)")
                    else:
                        drag_hold_start_time = time.time()
                last_position = (pred_x, pred_y)
            else:
                if pen_has_been_seen:
                    if pen_disappeared_time is None:
                        pen_disappeared_time = time.time()
                        print("👻 Pen disappeared - starting disappearance timer")
                    if pen_is_down:
                        pyautogui.mouseUp()
                        pen_is_down = False
                        print("🖌 PEN LIFTED (pen disappeared)")
                    if vk_controller.open_keyboard11:
                        if vk_controller.hover_start_time:
                            disappeared_duration = time.time() - pen_disappeared_time
                            if disappeared_duration > 3.0:
                                vk_controller.close_virtual_keyboard()
                    
                    hold_start_time = None
                    right_click_pending = False
                    normal_mode_click_done = False
                    normal_mode_dbclick_done = False
                    scroll_mode = False
                    vk_controller.hover_start_time = None

            cv2.imshow("Tracking", warped_frame)
            cv2.imshow("Mask", final_mask)

        if cv2.waitKey(1) == ord('q'):
            if pen_is_down:
                pyautogui.mouseUp()
                print("🛑 Program exit - pen lifted")
            break

    tracker.release()
    cv2.destroyAllWindows()
if __name__ == "__main__":
    main()

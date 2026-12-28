import cv2
import numpy as np

class GreenPenTracker:
    def __init__(self, camera_index=5):
        self.cap = cv2.VideoCapture(camera_index)
        
        # Background subtractor with default parameters
        self.bg_subtractor = cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=50, detectShadows=False)
        
        # Color detection parameters (unchanged)
        self.lower_green = np.array([35, 80, 80])
        self.upper_green = np.array([85, 255, 255])
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        
        # New blending weights
        self.bg_weight = 0.3  # Lower weight for background subtraction
        self.color_weight = 0.7  # Higher weight for color detection

    def process_frame(self, frame=None):
        ret, frame = self.cap.read()
        if not ret:
            return None, None, None

        # 1. Get background subtraction mask (weighted lightly)
        fg_mask = self.bg_subtractor.apply(frame)
        fg_mask = cv2.convertScaleAbs(fg_mask, alpha=self.bg_weight)
        
        # 2. Get color detection mask (weighted heavily)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        color_mask = cv2.inRange(hsv, self.lower_green, self.upper_green)
        color_mask = cv2.convertScaleAbs(color_mask, alpha=self.color_weight)
        
        # 3. Blend both detection methods
        combined_mask = cv2.addWeighted(fg_mask, 1, color_mask, 1, 0)
        _, final_mask = cv2.threshold(combined_mask, 128, 255, cv2.THRESH_BINARY)
        
        # Original morphology and contour detection
        final_mask = cv2.morphologyEx(final_mask, cv2.MORPH_OPEN, self.kernel)
        final_mask = cv2.morphologyEx(final_mask, cv2.MORPH_CLOSE, self.kernel)
        
        contours, _ = cv2.findContours(final_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detected_positions = []
        
        for contour in contours:
            if cv2.contourArea(contour) > 10:
                M = cv2.moments(contour)
                if M["m00"] != 0:
                    center_x = int(M["m10"] / M["m00"])
                    center_y = int(M["m01"] / M["m00"])
                    detected_positions.append((center_x, center_y))
                    cv2.circle(frame, (center_x, center_y), 5, (0, 0, 255), -1)
        
        return frame, final_mask, detected_positions

    # Keep all other methods exactly the same
    def get_frame(self):
        ret, frame = self.cap.read()
        if not ret:
            print("⚠️ Failed to read frame from camera!")
            return None
        return frame
    
    def release(self):
        self.cap.release()
        cv2.destroyAllWindows()
if __name__ == "__main__":
    tracker = GreenPenTracker()
    
    while True:
        frame, final_mask, positions = tracker.process_frame()
        if frame is None:
            break
        
        # Display results
        cv2.imshow("Original Frame with Red Dots", frame)
        cv2.imshow("Green Pen Detection", final_mask)
        
        # Exit on 'q' key
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    tracker.release()

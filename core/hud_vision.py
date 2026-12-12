"""Local, non-identifying face and hand cues for the central camera HUD.

This module accepts frames only from the user-started HUD camera stream. It
keeps a short-lived set of landmarks in memory, draws them onto the current
preview, and returns numeric movement cues to the HUD. It never records frames
or sends camera data to a model service or network.
"""

from __future__ import annotations

import time
from pathlib import Path


class LocalHudVision:
    """Run optional Face Landmarker and the existing local hand tracker."""

    _FACE_OVAL = (
        10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365,
        379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93,
        234, 127, 162, 21, 54, 103, 67, 109,
    )
    _LEFT_EYE = (
        33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160,
        161, 246,
    )
    _RIGHT_EYE = (
        362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386,
        385, 384, 398,
    )
    _LIPS = (
        61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 308, 324, 318,
        402, 317, 14, 87, 178, 88, 95, 78,
    )

    def __init__(self) -> None:
        self.cv2 = None
        self.np = None
        self.hand_tracker = None
        self.draw_hands = None
        self.face_landmarker = None
        self.face_error = ""
        self.hand_error = ""
        self._frame_index = 0
        self._last_face_at = 0.0
        self._face_points: tuple[tuple[float, float], ...] = ()
        self._face_values = self._empty_face()
        self._hands: tuple[dict, ...] = ()
        self._hand_objects: tuple = ()
        self._last_hands_at = 0.0
        self._last_timestamp_ms = 0

        try:
            import cv2
            import numpy as np

            self.cv2, self.np = cv2, np
        except Exception as exc:
            self.face_error = f"OpenCV unavailable: {type(exc).__name__}"
            self.hand_error = self.face_error
            return

        try:
            from plugins import _hands

            if _hands.models_present():
                self.hand_tracker = _hands.Tracker(max_hands=2)
                self.draw_hands = _hands.draw_hands
            else:
                self.hand_error = "Hand landmark models are missing."
        except Exception as exc:
            self.hand_error = f"Hand tracking unavailable: {type(exc).__name__}"

        try:
            import mediapipe as mp
            from core.paths import resource

            model = Path(resource("models", "face", "face_landmarker.task"))
            if not model.is_file():
                self.face_error = "The local face landmark model is missing."
            else:
                options = mp.tasks.vision.FaceLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
                    running_mode=mp.tasks.vision.RunningMode.VIDEO,
                    num_faces=1,
                    output_face_blendshapes=True,
                    min_face_detection_confidence=0.5,
                    min_face_presence_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                self.face_landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(
                    options
                )
        except Exception as exc:
            self.face_error = f"Face tracking unavailable: {type(exc).__name__}"

    @staticmethod
    def _empty_face() -> dict:
        return {
            "face": False,
            "face_x": 0.5,
            "face_y": 0.5,
            "gaze_x": 0.0,
            "gaze_y": 0.0,
            "jaw_open": 0.0,
            "brow_activity": 0.0,
        }

    @property
    def label(self) -> str:
        if self.face_landmarker is not None and self.hand_tracker is not None:
            return "FACE · EYES · HANDS · LOCAL"
        if self.face_landmarker is not None:
            return "FACE · EYES · LOCAL"
        if self.hand_tracker is not None:
            return "HANDS · LOCAL"
        return "MOTION ONLY · LOCAL"

    @staticmethod
    def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
        return max(low, min(high, float(value)))

    def _read_face(self, frame, now: float) -> None:
        if self.face_landmarker is None:
            return
        cv2, np = self.cv2, self.np
        height, width = frame.shape[:2]
        scale = min(1.0, 640.0 / max(1.0, float(width)))
        if scale < 1.0:
            input_frame = cv2.resize(
                frame,
                (max(1, int(width * scale)), max(1, int(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            input_frame = frame
        rgb = cv2.cvtColor(input_frame, cv2.COLOR_BGR2RGB)
        import mediapipe as mp

        timestamp_ms = max(self._last_timestamp_ms + 1, int(now * 1000))
        self._last_timestamp_ms = timestamp_ms
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.face_landmarker.detect_for_video(image, timestamp_ms)
        faces = result.face_landmarks or []
        if not faces:
            self._face_points = ()
            self._face_values = self._empty_face()
            self._last_face_at = now
            return

        landmarks = faces[0]
        points = tuple((float(point.x), float(point.y)) for point in landmarks)
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        face = self._empty_face()
        face["face"] = True
        face["face_x"] = (min(xs) + max(xs)) / 2.0
        face["face_y"] = (min(ys) + max(ys)) / 2.0

        # The iris centers (468, 473) are measured relative to each eye's
        # corners and lids. This is a gaze direction cue, not eye identity.
        gaze_x, gaze_y = [], []
        for iris, corner_a, corner_b, upper, lower in (
            (468, 33, 133, 159, 145),
            (473, 362, 263, 386, 374),
        ):
            a, b, pupil = (
                np.asarray(points[index], dtype=np.float32)
                for index in (corner_a, corner_b, iris)
            )
            axis = b - a
            length2 = float(axis @ axis)
            if length2 > 1e-6:
                horizontal = float((pupil - a) @ axis / length2)
                gaze_x.append(self._clamp((horizontal - 0.5) * 2.0))
            top_y, bottom_y = points[upper][1], points[lower][1]
            eye_height = bottom_y - top_y
            if abs(eye_height) > 1e-5:
                vertical = (pupil[1] - top_y) / eye_height
                gaze_y.append(self._clamp((vertical - 0.5) * 2.0))
        if gaze_x:
            face["gaze_x"] = float(sum(gaze_x) / len(gaze_x))
        if gaze_y:
            face["gaze_y"] = float(sum(gaze_y) / len(gaze_y))

        if result.face_blendshapes:
            scores = {
                item.category_name: float(item.score)
                for item in result.face_blendshapes[0]
            }
            face["jaw_open"] = max(0.0, min(1.0, scores.get("jawOpen", 0.0)))
            face["brow_activity"] = max(
                0.0,
                min(
                    1.0,
                    max(
                        scores.get("browInnerUp", 0.0),
                        scores.get("browDownLeft", 0.0),
                        scores.get("browDownRight", 0.0),
                    ),
                ),
            )
        self._face_points = points
        self._face_values = face
        self._last_face_at = now

    def _read_hands(self, frame, now: float) -> None:
        if self.hand_tracker is None:
            return
        try:
            found = self.hand_tracker.process(frame, now)
            self._hand_objects = tuple(found)
            self._last_hands_at = now
            self._hands = tuple(
                {
                    "pose": str(hand.pose),
                    "x": max(0.0, min(1.0, float(hand.palm[0]))),
                    "y": max(0.0, min(1.0, float(hand.palm[1]))),
                }
                for hand in found
            )
        except Exception as exc:
            self.hand_error = f"Hand tracking paused: {type(exc).__name__}"
            self.hand_tracker = None
            self.draw_hands = None
            self._hand_objects = ()
            self._hands = ()

    def _draw_face(self, frame) -> None:
        if not self._face_points:
            return
        cv2 = self.cv2
        height, width = frame.shape[:2]

        def polygon(indices, color, thickness=1):
            pts = self.np.asarray(
                [
                    (int(self._face_points[i][0] * width), int(self._face_points[i][1] * height))
                    for i in indices
                ],
                dtype=self.np.int32,
            )
            cv2.polylines(frame, [pts], True, color, thickness, cv2.LINE_AA)

        # A sparse contour mesh keeps the user's face readable under the HUD.
        polygon(self._FACE_OVAL, (255, 205, 80), 1)
        polygon(self._LEFT_EYE, (255, 245, 180), 1)
        polygon(self._RIGHT_EYE, (255, 245, 180), 1)
        polygon(self._LIPS, (255, 205, 80), 1)
        for iris in (468, 473):
            x, y = self._face_points[iris]
            cv2.circle(
                frame,
                (int(x * width), int(y * height)),
                max(2, width // 420),
                (100, 255, 255),
                -1,
                cv2.LINE_AA,
            )

    def update(self, frame, now: float | None = None) -> tuple[object, dict]:
        """Annotate one live frame and return transient tracking cues."""
        now = time.monotonic() if now is None else float(now)
        self._frame_index += 1
        if self.hand_tracker is not None:
            self._read_hands(frame, now)
        if self.face_landmarker is not None and self._frame_index % 2 == 0:
            try:
                self._read_face(frame, now)
            except Exception as exc:
                self.face_error = f"Face tracking paused: {type(exc).__name__}"
                try:
                    self.face_landmarker.close()
                except Exception:
                    pass
                self.face_landmarker = None
                self._face_points = ()
                self._face_values = self._empty_face()

        if self.draw_hands is not None and self._hand_objects:
            # The existing helper draws the same 21-point skeleton used by
            # JARVIS's gesture plugin, without starting its camera or actions.
            try:
                self.draw_hands(frame, list(self._hand_objects))
            except Exception as exc:
                # An overlay failure should never take down the live preview.
                self.hand_error = f"Hand overlay paused: {type(exc).__name__}"
                self.draw_hands = None

        if now - self._last_face_at <= 0.35:
            try:
                self._draw_face(frame)
            except Exception as exc:
                # Keep the camera available even if a backend returns bad
                # landmark coordinates for one frame.
                self.face_error = f"Face overlay paused: {type(exc).__name__}"
                self._face_points = ()

        active_hands = self._hands if now - self._last_hands_at <= 0.35 else ()
        face = dict(self._face_values) if now - self._last_face_at <= 0.35 else self._empty_face()
        if active_hands:
            label = self.label + " · " + ", ".join(
                str(hand["pose"]).upper() for hand in active_hands
            )
        else:
            label = self.label
        status = {
            **face,
            "hands": active_hands,
            "label": label,
            "face_error": self.face_error,
            "hand_error": self.hand_error,
        }
        return frame, status

    def close(self) -> None:
        if self.face_landmarker is not None:
            try:
                self.face_landmarker.close()
            except Exception:
                pass
            self.face_landmarker = None

# SignBridge current-version control guide

This is the short guide for operating the current version.

## 1. Start the app

Double-click `Start SignBridge.vbs`. PowerShell is needed only for the one-time setup.
If SignBridge is already open, switch to its taskbar window. One window owns the local staff queue.

## 2. Choose the camera

The numbers select camera devices. They are not quality settings.

- **0 — default camera:** normally the built-in laptop webcam. Use this first.
- **1 — second camera:** another USB, virtual or phone camera, if installed.
- **2 — third camera:** a third installed camera, if one exists.

On this laptop, the check on 5 October found:

- **0:** Integrated Camera.
- **1:** OBS Virtual Camera. It is normally black unless OBS is open and configured.
- **2:** no camera was found.

Therefore, use **0** for the built-in camera. Choosing 1 or 2 cannot improve camera 0's quality.

If the picture is correct, leave it on 0. If it is black, unavailable or shows the wrong camera, try 1 and press **Restart**. Then try 2 only if needed. Changing the number does not delete training data.

The status below the picture shows the actual resolution and speed. The new version requests 1280×720, but the webcam may choose a lower resolution if that is all it supports.

For timed clips in **SignBridge agent**, **Train model** and **Final test**, wait for **Signing…**.
Each timed clip needs at least six processed frames covering at least half of the recording.
If you see **Too few frames**, try again. The agent also offers **Use selected sign**.

### Important result from this laptop

The built-in Realtek camera currently offers desktop apps only **160×120 at 10 FPS**. That is why the enlarged image looks soft or pixelated. SignBridge now enlarges the raw picture more smoothly and draws the hand lines after enlarging, so the overlay is cleaner. It cannot invent missing image detail.

The installed camera driver is from 24 March 2020. Before the summit, the safe options are:

1. Open **Windows Update > Advanced options > Optional updates** and install an official Lenovo/Realtek camera update if one is offered.
2. Alternatively, use **Lenovo Support** for the exact **Lenovo Legion 5 15IMH05H (model 81Y6)**. Do not use a random driver-download website.
3. If no official update is available, use a normal USB webcam. This is the most dependable quick fix.

Restart Windows after a driver update, then open SignBridge. A successful fix will make the status show at least 640×360 instead of 160×120.

## 3. Get a clean camera result

- Put light in front of you, not behind you.
- Keep the camera still.
- Keep the complete hand inside the frame.
- Stay roughly an arm's length from the camera.
- Close browser, Teams, Zoom and Camera windows that may also use the webcam.
- Move clearly rather than extremely quickly.

## 4. Use the SignBridge agent

1. Open **SignBridge agent**. The current phase is fixed to ASL with English output.
2. Press **Record a request sign**, wait for the countdown and perform one supported sign.
3. Confirm the camera suggestion. If it is wrong or says **Not sure**, retry or use **Correction fallback**.
4. Choose the exact request.
5. Read the complete sentence, then press **Confirm and show to staff**.
6. Read the **Agent action** card. Local task IDs such as `SB-001` are saved on this computer.
7. Open **Staff desk** to accept the task, save a reply and mark the service delivered, wrong or cancelled. Return to the agent so the guest can confirm whether the request was actually resolved. A webhook notification happens only when an administrator has configured and enabled it.
8. Staff can type a reply and press **Show reply**.
9. Press **Continue with another sign** to keep the earlier reply in memory.
10. Press **End and clear signer session** before the next person uses the app. This clears the conversation but leaves the task outcome under staff control.

If staff delivers several requests, read the ticket number and title before answering.
Press **Review next delivered request** to check the next one. You can ask staff to
repeat a reply and still return to a delivered ticket.

Press **Competition demo** to hide setup and experimental tabs during a presentation. It accepts only `Help`, followed by hotel check-in assistance, a room/hotel service request or an interpreter request. Press **Show setup tools** to restore the broader prototype controls.

SignBridge will not speak or run an action until the sign and complete request have both been confirmed. The choices after a sign are predefined buttons; they are not a translated sentence. A staff webhook is optional; reservation, room-key and interpreter services are not connected.

## 5. Recognize a sign

1. Open **Recognize** (or **Use** in a smaller window).
2. Press **Start recognition** and perform one sign when you are ready.
3. The app watches recent movement until two confident checks agree. It then shows one result and stops watching.
4. Press **Stop recognition** any time. If the app has suggested signs, you can choose the intended one. Press **Start recognition** again for the next sign.

**Recognize**, **Train model** and **Final test** support `Hello`, `Help`, `Water` and `Again` in ASL. Training your own or a remote person's clip requires consent. **Import short video** accepts one consented 2–5 second clip containing exactly the selected sign.

**Import a PopSign training folder** can add up to 30 licensed, varied training clips for `Hello`, `Help` or `Water`. It accepts only the official `game/train` split and keeps test data separate. See `ASL_DATASET_IMPORT.md`.

This is separate from computer control.

## 6. Turn computer control on

The control gestures are generic shortcuts. They are not ASL signs.

1. Open **Computer control**.
2. Choose a mode.
3. Press **Turn computer control on**.
4. Hold an open palm until the status says **ARMED**.
5. Press **Stop computer control** when finished.

Leaving the Computer control tab also stops it.

## 7. Volume and slides mode

| Gesture | Action |
| --- | --- |
| Thumb up | Volume up one step |
| Thumb down | Volume down one step |
| Victory / two fingers | Next slide |
| One index finger pointing up | Previous slide |

Hold the gesture until the screen says **steady**. Each hold sends only one command. Fully release or change the gesture before giving the next command.

For PowerPoint, start the slideshow first and leave it as the active window. SignBridge can remain behind it while the camera continues running.

## 8. Mouse mode

1. Arm control with an open palm.
2. Raise one index finger. The first detection anchors to the pointer's current position, so it should not jump across the screen.
3. Move the pointing finger slowly to move the pointer.
4. Lower the finger to pause. Reposition your hand, then point again to continue.
5. While pointing, touch the thumb and index fingertip together once to click.

Open palms and random hand movement do not move the pointer. Movement is relative, slowed and limited per frame.

## 9. If control feels unstable

Press **Stop computer control** first. Then:

- Use one hand for control.
- Move farther from the camera if the hand fills most of the picture.
- Improve front lighting.
- Keep the palm facing the camera for the safety hold.
- Make one clear gesture, hold it, then release it fully.
- Use **Volume and slides** for the summit if mouse mode is still uncomfortable. It is safer and easier to demonstrate.

The revised mouse mode no longer maps one hand position directly to the whole screen. Pointing starts from the pointer's current position, tiny movements are ignored, large steps are limited, and lowering the index finger pauses movement. This reduces jumping, but the 160×120 camera feed can still limit accuracy.

## 10. If the camera shows coloured static

The older version used a low-latency buffer setting that this Realtek camera cannot handle. That setting has been removed. The current version also ignores obvious rainbow-noise frames and reconnects automatically up to three times.

If coloured static remains, close every SignBridge, Camera, Zoom, Teams and browser camera window. Open SignBridge once and use camera 0. Press **Restart** once only if needed.


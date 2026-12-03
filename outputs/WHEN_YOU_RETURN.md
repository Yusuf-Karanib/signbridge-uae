# Read this when you return

**3 December update.** The personal model has been retrained. Start with
[current demo readiness](../README.md#demo-readiness-on-3-december-2026).
The notes below describe the October build and its next steps at the time.

The software foundation is built and tested. The current phase exposes 4 ASL candidate choices with English output, improved hand tracking, consented webcam or short-video training, optional licensed PopSign training-folder import, confidence rejection, a controlled hotel workflow, a visible agent progress trail, guest outcome confirmation, a persistent Staff desk, a focused competition-demo view, aggregate evidence export, deletion controls, an optional staff webhook, a separate final-test report and an optional computer-control tab. Emirati work is saved but deferred until after ASL feedback.

The 25 October review added remote **Final test → Import test video**, corrected confidence training, consistent visibility rejection, all-attempt service evidence and full journey timing. Retrain the ASL model once; saved samples were kept. See `docs/REVIEW_2026_10_25.md` for the review and `docs/STARTUP_PROGRAMME_ROADMAP.md` for the startup route.

For the full beginner explanation, read `docs/FULL_BEGINNER_GUIDE.md`.

A personalized ASL model trained only on Yusuf exists. It is not proof that the system works for new people. PopSign can add varied training people for three signs, but a fluent ASL signer and untouched final testers are still required.

## Your next actions

1. Open Howspace, record the actual deadline and confirm whether adapting the earlier public detector into this new agent capability is eligible; no reply has been recorded here.
2. Read `docs/COMPETITION_GUIDE.md`; it contains the corrected competition plan.
3. Start the app with `Start SignBridge.vbs`; it does not keep PowerShell open.
4. Ask a fluent signer and Deaf target users to validate the `Help` flow first.
5. Confirm consent before collecting any landmark sample.
6. Retrain and test ASL with completely unseen people before restarting Emirati work.
7. Run 20 complete desk trials and export the evidence; attempt tracking and complete journey timing are now built. Compare the flow with simply offering an accessible help button.

Do not call it a full translator or a working bilingual MVP. Call it a **bounded sign-assisted hotel access prototype**. Tasks are local unless an administrator enables the optional webhook; the webhook still does not make reservations, issue room keys or request interpreters. The computer-control gestures are a separate generic-gesture experiment and are not part of the competition pitch.

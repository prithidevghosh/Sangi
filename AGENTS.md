# Working on Sangi

Use the checkout in `~/Documents/sangi`. Split changes into small, coherent commits. Verify and push each completed chunk to the configured GitHub remote as work progresses. Keep credentials, generated device credentials, APKs, and local environment files out of Git.

Add product usage quotas or session-duration limits only when the user explicitly asks for them.

For every behavior change, add coverage for the failure that prompted it and run the complete backend, native unit, and Android ride, YouTube, call-screening and shared-message regression suites before release. Use a disposable emulator for paid-action tests. Fix any failure and rerun the affected suites before deploying. Check the native Android release build and Android lint as well. Push and pull-request checks are defined in .github/workflows/regression.yml.

## Working alongside another agent

Use a separate branch or worktree for concurrent edits. Fetch the current main branch and compare the combined changes before merging. Preserve the approved **native Android** home and Settings screens, including the radio artwork, serif lettering and two-way voice dial. Build and inspect the launchable native APK on an emulator in idle, listening and Settings states. Compare the home screen with [the native visual reference](docs/media/sangi-home.png) and run `tests/emulator_home.py` to check Settings and back navigation before installing it on a phone.

Agree which agent owns the Realme install and the live backend rollout in the shared work session. Do not replace a phone build or shift production traffic while another agent is testing it. Record the tested commit, package, and active backend revision when handing over.

# Working on Sangi

Use the checkout in `~/Documents/sangi`. Split changes into small, coherent commits. Verify and push each completed chunk to the configured GitHub remote as work progresses. Keep credentials, generated device credentials, APKs, and local environment files out of Git.

Add product usage quotas or session-duration limits only when the user explicitly asks for them.

For every behavior change, add coverage for the failure that prompted it and run the complete backend, native unit, and Android ride, YouTube, call-screening and shared-message regression suites before release. Use a disposable emulator for paid-action tests. Fix any failure and rerun the affected suites before deploying. Check the native Android release build and Android lint as well. Push and pull-request checks are defined in .github/workflows/regression.yml.

# Contributing to JARVIS Core (Peter Ecosystem)

Thanks for wanting to help! Contributions of every size are welcome: bug fixes, features, docs, translations and testing on real devices.

## Getting started
1. Fork the repo and clone your fork.
2. Install the desktop core dependencies and run it:
   ```bash
   pip install psutil pillow
   python core.py
   ```
3. Open `client.html` (mobile client) or `display.html` (desktop dashboard) and point it at your core URL.
4. For the iOS bridge, see [jarvis-bridge-ios/README.md](jarvis-bridge-ios/README.md). It needs a real iPhone because HealthKit doesn't run in the simulator.

## Finding something to work on
- Issues labelled **good first issue** are small and well-scoped, so they're a good place to start.
- Issues labelled **help wanted** are bigger tasks where help is especially welcome.
- Have an idea? Open an issue first so we can talk it through before you write lots of code.

## Making a pull request
1. Create a branch: `git checkout -b fix/short-description`.
2. Keep each PR focused on one change.
3. Test it: run `core.py` and check that the clients still connect.
4. Describe **what** you changed and **why** in the PR. Add screenshots for UI changes.
5. Link the issue it fixes, e.g. `Fixes #3`.

## Ground rules
- **Never commit secrets**: no tokens, `config.json`, `.env`, logs or tunnel URLs. `.gitignore` covers the usual ones.
- Keep the desktop core on the Python standard library plus `psutil` and `Pillow` unless there's a strong reason to add a dependency.
- Be kind and respectful in issues and reviews.

## Languages
Docs and issues can be in **English or Hindi**. Hindi translations of the docs are very welcome!

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).

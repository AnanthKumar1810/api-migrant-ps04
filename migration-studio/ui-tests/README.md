# UI interaction checks

These development-only checks execute the trusted app.js in jsdom against a running local server. They exercise real HTTP actions and real WSL isolation, including custom tests and registered fixtures. They do not render CSS, control a browser, or qualify native file-picker dialogs. No uploaded Python is executed by this Node process.

Use a Node version supported by jsdom 31.2.0. In this folder run `npm install --ignore-scripts`, start the app using a separate test state directory, then run `npm test -- http://127.0.0.1:PORT` with its actual printed URL. The checks create synthetic saved migrations and write evidence/v1-6-ui-checks.json. Never point them at a remote service. The app's Windows runtime does not need Node or these development dependencies.

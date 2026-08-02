# Commit bundled frontend assets

The Vite production build is committed inside the Python package alongside the
React source and verified for freshness in CI. Although generated JavaScript
adds repository noise, this lets wheels and clean editable installs launch the
bundled app without Node.js or an extra frontend build step.

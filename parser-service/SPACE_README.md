---
title: Leapest SVOC Parser
emoji: 📚
colorFrom: purple
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Leapest SVOC parser

Free CPU Docker Space for an English dependency-parser prototype.

- GET `/health` checks whether the server is running.
- POST `/analyze` accepts `text` as multipart form data.
- POST `/extract` accepts PNG/JPG/WebP/PDF via the `file` field.
- This prototype **does not guarantee accurate school-grammar SVOC**.
- Do not upload private material. Rate limiting and authentication are not implemented.

Copy this file to **README.md at the root of the Hugging Face Space repository**.
Copy the remaining `parser-service` files, including `Dockerfile`, to that same root.

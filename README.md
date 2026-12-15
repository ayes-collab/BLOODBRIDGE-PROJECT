# Blood Bridge
React + Flask blood donor and request coordination demo.

## Run locally
1. Python 3.10+: `cd backend && python -m venv .venv`
2. Activate venv (`source .venv/bin/activate`, Windows: `.venv\\Scripts\\activate`)
3. `pip install -r requirements.txt && python app.py`
4. In another terminal: `cd frontend && npm install && npm run dev`
5. Open the Vite URL (usually http://localhost:5173). API defaults to http://localhost:5000/api.

Set `SEED_DEMO=true` in the root `.env` to create demo accounts:
- admin@bloodbridge.local / Admin123!
- hospital@bloodbridge.local / Hospital123!
- donor@bloodbridge.local / Donor123!
- patient@bloodbridge.local / Patient123!

SQLite is the working local database. DynamoDB helper/setup and IAM policy are included for AWS integration; configure and verify your own AWS resources before selecting DynamoDB in production. Never store AWS access keys in source code.

## AWS EC2 outline
Create Ubuntu EC2, restrict SSH, attach an IAM role using `aws/iam-policy.json` (replace ACCOUNT_ID), install Python/Node/Nginx, configure `.env`, build frontend (`npm run build`), run Gunicorn with `aws/blood-bridge.service`, configure `aws/nginx.conf`, point DNS to EC2, then enable TLS using Certbot. Use `VITE_API_URL=/api` for a same-origin Nginx deployment.

## Important
This is a college demonstration starter, not a clinically validated transfusion system. Medical eligibility, compatibility and emergency decisions must be made by qualified healthcare professionals. Do not use this platform as an emergency dispatch service. Before real-world use, add identity verification, audit trails, rate limiting, backups, monitoring, privacy/consent workflows and independent security review.

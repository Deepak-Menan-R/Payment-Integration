# Razorpay Flask Payment Integration

A simple learning project to demonstrate Razorpay payment flow in Flask without using the official Razorpay SDK. Uses direct API requests with `requests`, a SQLite backend via `Flask-SQLAlchemy`, and basic webhook handling. 

## Features

- Create Razorpay order (`/create-order`)
- Verify Razorpay payment signature (`/verify-payment`)
- Handle webhooks (`/webhook`) for `payment.captured`, `payment.failed`, `order.paid`
- List stored orders (`/orders`)
- Simple web UI (`/`, `/success`)
- Persistence with SQLite (`razorpay_learning.db`)

## Requirements

- Python 3.8+
- Flask
- Flask-SQLAlchemy
- python-dotenv
- requests

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Environment Variables

Create a `.env` file in project root and set:

```ini
FLASK_SECRET_KEY=your-secret-key
RAZORPAY_KEY_ID=your_razorpay_key_id
RAZORPAY_KEY_SECRET=your_razorpay_key_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_secret (optional, for webhook signature validation)
```

## Run Locally

```bash
python app.py
```

Open `http://localhost:5000` in browser.

## API Endpoints

- `GET /` — home page with payment form
- `POST /create-order` — creates a Razorpay order
  - JSON body: `{ "amount": 100 }` (INR)
- `POST /verify-payment` — verifies payment signature
  - JSON body: `{ "razorpay_order_id": "...", "razorpay_payment_id": "...", "razorpay_signature": "..." }`
- `POST /webhook` — receives and handles Razorpay webhooks
- `GET /orders` — returns JSON list of stored orders
- `GET /success` — payment success page

## Database

- `Order` model in `orders` table
- `Payment` model in `payments` table

Database is created automatically on startup (`db.create_all()`).

## Notes

- This repo is intended for learning and POV integration.
- Keep API keys secret; do not commit `.env` to version control.
- Razorpay amount is stored in paise (`amount_inr * 100`).

## License

MIT

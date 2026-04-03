"""
Razorpay Flask Integration — Learning Project
No razorpay SDK — uses requests directly (no pkg_resources issue)
"""

import os
import hmac
import hashlib
import json
import requests
from requests.auth import HTTPBasicAuth
from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# ─── Config ───────────────────────────────────────────────────────────────────
app.config["SECRET_KEY"]                     = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"]        = "sqlite:///razorpay_learning.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

RAZORPAY_KEY_ID     = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_BASE_URL   = "https://api.razorpay.com/v1"

def rz_auth():
    """Basic auth using Key ID + Secret — replaces the SDK client."""
    return HTTPBasicAuth(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)

db = SQLAlchemy(app)


# ─── Models ───────────────────────────────────────────────────────────────────

class Order(db.Model):
    __tablename__ = "orders"
    id                = db.Column(db.Integer, primary_key=True)
    razorpay_order_id = db.Column(db.String(100), unique=True, nullable=False)
    user_id           = db.Column(db.String(50), default="learner_001")
    amount            = db.Column(db.Integer, nullable=False)
    currency          = db.Column(db.String(10), default="INR")
    status            = db.Column(db.String(20), default="CREATED")
    created_at        = db.Column(db.DateTime, default=datetime.utcnow)
    payments          = db.relationship("Payment", backref="order", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "razorpay_order_id": self.razorpay_order_id,
            "amount": self.amount,
            "currency": self.currency,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "payments": [p.to_dict() for p in self.payments],
        }


class Payment(db.Model):
    __tablename__ = "payments"
    id                  = db.Column(db.Integer, primary_key=True)
    razorpay_payment_id = db.Column(db.String(100), unique=True, nullable=False)
    order_id            = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    status              = db.Column(db.String(20), default="PENDING")
    method              = db.Column(db.String(30))
    amount              = db.Column(db.Integer)
    error_reason        = db.Column(db.String(200))
    created_at          = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "razorpay_payment_id": self.razorpay_payment_id,
            "status": self.status,
            "method": self.method,
            "amount": self.amount,
        }


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html", key_id=RAZORPAY_KEY_ID)


@app.route("/create-order", methods=["POST"])
def create_order():
    try:
        data         = request.get_json()
        amount_inr   = int(data.get("amount", 1))
        amount_paise = amount_inr * 100

        response = requests.post(
            f"{RAZORPAY_BASE_URL}/orders",
            auth=rz_auth(),
            json={
                "amount":          amount_paise,
                "currency":        "INR",
                "payment_capture": 1,
            }
        )

        if response.status_code != 200:
            err = response.json().get("error", {}).get("description", "Unknown error")
            return jsonify({"success": False, "error": err}), 400

        rz_order = response.json()

        order = Order(razorpay_order_id=rz_order["id"], amount=amount_paise)
        db.session.add(order)
        db.session.commit()

        print(f"[ORDER CREATED] Internal: {order.id} | Razorpay: {rz_order['id']}")

        return jsonify({
            "success":  True,
            "order_id": rz_order["id"],
            "amount":   amount_paise,
            "currency": "INR",
        })

    except Exception as e:
        print(f"[ERROR] create_order: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/verify-payment", methods=["POST"])
def verify_payment():
    try:
        data                = request.get_json()
        razorpay_order_id   = data.get("razorpay_order_id")
        razorpay_payment_id = data.get("razorpay_payment_id")
        razorpay_signature  = data.get("razorpay_signature")

        message  = f"{razorpay_order_id}|{razorpay_payment_id}"
        expected = hmac.new(
            RAZORPAY_KEY_SECRET.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected, razorpay_signature):
            return jsonify({"success": False, "error": "Invalid signature"}), 400

        order = Order.query.filter_by(razorpay_order_id=razorpay_order_id).first()
        if not order:
            return jsonify({"success": False, "error": "Order not found"}), 404

        if Payment.query.filter_by(razorpay_payment_id=razorpay_payment_id).first():
            return jsonify({"success": True, "message": "Already processed"})

        db.session.add(Payment(
            razorpay_payment_id=razorpay_payment_id,
            order_id=order.id,
            status="CAPTURED",
            amount=order.amount,
        ))
        order.status = "PAID"
        db.session.commit()

        print(f"[VERIFIED] Payment: {razorpay_payment_id}")

        return jsonify({
            "success":    True,
            "message":    "Payment verified!",
            "payment_id": razorpay_payment_id,
            "order":      order.to_dict(),
        })

    except Exception as e:
        print(f"[ERROR] verify_payment: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
        payload        = request.get_data()
        received_sig   = request.headers.get("X-Razorpay-Signature", "")

        if webhook_secret:
            expected_sig = hmac.new(
                webhook_secret.encode("utf-8"),
                payload,
                hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(expected_sig, received_sig):
                return jsonify({"error": "Invalid signature"}), 400

        event_data = json.loads(payload)
        event      = event_data.get("event")
        print(f"[WEBHOOK] {event}")

        if event == "payment.captured":
            _handle_captured(event_data)
        elif event == "payment.failed":
            _handle_failed(event_data)
        elif event == "order.paid":
            _handle_order_paid(event_data)

        return jsonify({"status": "ok"}), 200

    except Exception as e:
        print(f"[WEBHOOK ERROR] {e}")
        return jsonify({"error": str(e)}), 500


def _handle_captured(event_data):
    p          = event_data["payload"]["payment"]["entity"]
    payment_id = p["id"]
    order_rp   = p["order_id"]
    if Payment.query.filter_by(razorpay_payment_id=payment_id).first():
        return
    order = Order.query.filter_by(razorpay_order_id=order_rp).first()
    if not order:
        return
    db.session.add(Payment(
        razorpay_payment_id=payment_id,
        order_id=order.id,
        status="CAPTURED",
        method=p.get("method"),
        amount=p.get("amount"),
    ))
    order.status = "PAID"
    db.session.commit()


def _handle_failed(event_data):
    p          = event_data["payload"]["payment"]["entity"]
    payment_id = p["id"]
    order_rp   = p["order_id"]
    if Payment.query.filter_by(razorpay_payment_id=payment_id).first():
        return
    order = Order.query.filter_by(razorpay_order_id=order_rp).first()
    if order:
        db.session.add(Payment(
            razorpay_payment_id=payment_id,
            order_id=order.id,
            status="FAILED",
            error_reason=p.get("error_description"),
        ))
        order.status = "FAILED"
        db.session.commit()


def _handle_order_paid(event_data):
    order_rp = event_data["payload"]["order"]["entity"]["id"]
    order    = Order.query.filter_by(razorpay_order_id=order_rp).first()
    if order and order.status != "PAID":
        order.status = "PAID"
        db.session.commit()


@app.route("/orders")
def list_orders():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])


@app.route("/success")
def success():
    return render_template(
        "success.html",
        payment_id=request.args.get("payment_id", ""),
        order_id=request.args.get("order_id", ""),
    )


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    print("\n" + "="*50)
    print("  Razorpay Learning App")
    print("  Open http://localhost:5000")
    print("="*50 + "\n")
    app.run(debug=True, port=5000)
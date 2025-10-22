from flask import Flask, request, jsonify
import os
import json
import pika

app = Flask(__name__)

# RabbitMQ connection settings
RABBIT_HOST = os.getenv('RABBIT_HOST', 'rabbitmq')
RABBIT_PORT = int(os.getenv('RABBIT_PORT', 5672))
RABBIT_USER = os.getenv('RABBIT_USER', 'guest')
RABBIT_PASS = os.getenv('RABBIT_PASS', 'guest')
QUEUE_NAME = os.getenv('NOTIFICATION_QUEUE', 'notification_queue')


def get_connection():
    credentials = pika.PlainCredentials(RABBIT_USER, RABBIT_PASS)
    params = pika.ConnectionParameters(host=RABBIT_HOST, port=RABBIT_PORT, credentials=credentials)
    return pika.BlockingConnection(params)


@app.route('/enqueue', methods=['POST'])
def enqueue():
    data = request.get_json() or {}
    if not data.get('email') or not (data.get('id') or data.get('donation_id')):
        return jsonify({'error': 'missing fields'}), 400

    # Normalize keys
    payload = {
        'email': data.get('email'),
        'donation_id': data.get('id') or data.get('donation_id'),
        'title': data.get('title'),
        'description': data.get('description'),
        'claimer_email': data.get('claimer_email')
    }

    try:
        conn = get_connection()
        ch = conn.channel()
        ch.queue_declare(queue=QUEUE_NAME, durable=True)
        ch.basic_publish(
            exchange='',
            routing_key=QUEUE_NAME,
            body=json.dumps(payload),
            properties=pika.BasicProperties(delivery_mode=2)  # persistent
        )
        conn.close()
    except Exception as e:
        app.logger.error(f"Failed to enqueue message: {e}")
        return jsonify({'error': 'enqueue_failed'}), 500

    return jsonify({'status': 'enqueued'}), 200


if __name__ == '__main__':
    port = int(os.getenv('ENQUEUE_PORT', 5002))
    app.run(host='0.0.0.0', port=port)

"""Publicación confirmada de mensajes persistentes y colas durables."""
import json
import os
import sys

import pika

COLA = "reposync.publicaciones"
FALLIDAS = "reposync.fallidas"


def conectar():
    return pika.BlockingConnection(pika.ConnectionParameters(
        host=os.getenv("RABBIT_HOST", "rabbitmq"),
        port=int(os.getenv("RABBIT_PORT", "5672")),
        credentials=pika.PlainCredentials(os.getenv("RABBIT_USER", "lab"), os.getenv("RABBIT_PASS", "lab")),
        heartbeat=30, blocked_connection_timeout=2, socket_timeout=2,
        stack_timeout=3, connection_attempts=1,
    ))


def declarar(canal):
    canal.queue_declare(queue=FALLIDAS, durable=True)
    canal.queue_declare(queue=COLA, durable=True, arguments={
        "x-dead-letter-exchange": "", "x-dead-letter-routing-key": FALLIDAS,
    })


def publicar(uid):
    conexion = conectar()
    try:
        canal = conexion.channel()
        declarar(canal)
        canal.confirm_delivery()
        canal.basic_publish(exchange="", routing_key=COLA,
            body=json.dumps({"id": uid}).encode(), mandatory=True,
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json", message_id=uid))
    finally:
        if conexion.is_open:
            conexion.close()


if __name__ == "__main__":
    try:
        publicar(json.load(sys.stdin)["id"])
        print("CONFIRMADO", flush=True)
    except Exception as error:
        print(type(error).__name__, file=sys.stderr, flush=True)
        sys.exit(1)

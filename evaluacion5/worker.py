"""Consumidor con ACK posterior a la transacción persistente en el dominio."""
import json
import os
import time

import grpc
import pika
import mensajeria
import servicio_pb2 as pb
import servicio_pb2_grpc as rpc

DESTINO = os.getenv("GRPC_HOST", "grpc") + ":" + os.getenv("GRPC_PORT", "50051")
TRABAJO_SEG = float(os.getenv("TRABAJO_SEG", "8"))
ACK_DEMORA = float(os.getenv("ACK_DEMORA", "0"))


def consumir():
    conexion = mensajeria.conectar()
    canal = conexion.channel()
    mensajeria.declarar(canal)
    canal.basic_qos(prefetch_count=1)

    def recibir(ch, metodo, props, cuerpo):
        try:
            m = json.loads(cuerpo)
            uid = m["id"]
            if not isinstance(uid, str) or not uid or len(uid) > 80:
                raise ValueError("ID inválido")
        except (ValueError, TypeError, KeyError, UnicodeError):
            print("[worker] mensaje inválido -> reposync.fallidas", flush=True)
            ch.basic_nack(metodo.delivery_tag, requeue=False)
            return
        print(f"[worker] procesando id={uid} reentregado={metodo.redelivered}", flush=True)
        conexion.sleep(TRABAJO_SEG)
        try:
            with grpc.insecure_channel(DESTINO) as remoto:
                r = rpc.RepoSyncStub(remoto).ProcesarTarea(pb.TareaId(id=uid), timeout=2)
        except grpc.RpcError as e:
            if e.code() in (grpc.StatusCode.NOT_FOUND, grpc.StatusCode.INVALID_ARGUMENT):
                print(f"[worker] id={uid} rechazado={e.code().name} -> reposync.fallidas", flush=True)
                ch.basic_nack(metodo.delivery_tag, requeue=False)
            else:
                print(f"[worker] id={uid} gRPC={e.code().name}; reencolo SIN ACK", flush=True)
                conexion.sleep(1)
                ch.basic_nack(metodo.delivery_tag, requeue=True)
            return
        print(f"[worker] resultado persistido id={uid} head={r.head} duplicado={r.duplicado}", flush=True)
        if ACK_DEMORA:
            conexion.sleep(ACK_DEMORA)
        ch.basic_ack(metodo.delivery_tag)
        print(f"[worker] ACK id={uid} estado={r.estado}", flush=True)

    canal.basic_consume(queue=mensajeria.COLA, on_message_callback=recibir, auto_ack=False)
    print(f"[worker] listo cola={mensajeria.COLA} durable=True auto_ack=False prefetch=1", flush=True)
    try:
        canal.start_consuming()
    finally:
        if conexion.is_open:
            conexion.close()


if __name__ == "__main__":
    while True:
        try:
            consumir()
        except (pika.exceptions.AMQPError, OSError) as error:
            print(f"[worker] conexión perdida: {type(error).__name__}; reconecto en 2 s", flush=True)
            time.sleep(2)

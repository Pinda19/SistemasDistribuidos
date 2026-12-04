"""Consumidor sin estado: ejecuta RepoSync mediante Pyro5 y ACK posterior."""
import os
import time
from cola import conectar, declarar_cola, env_bool, leer, log, nombre_cola
from cliente_pyro import repositorio
from operaciones_cola import argumentos
from Pyro5.errors import CommunicationError, NamingError
import dominio

COLA = nombre_cola(os.getenv('COLA', 'operaciones'))
AUTO_ACK = env_bool('AUTO_ACK')
PREFETCH = int(os.getenv('PREFETCH', '1'))
TRABAJO_SEG = float(os.getenv('TRABAJO_SEG', '3'))


def main():
    conexion = conectar()
    canal = conexion.channel()
    declarar_cola(canal, COLA)
    canal.basic_qos(prefetch_count=PREFETCH)

    def recibir(ch, metodo, props, cuerpo):
        tag = metodo.delivery_tag
        try:
            m = leer(cuerpo)
            if not isinstance(m, dict) or not isinstance(m.get('uid'), str) or not m['uid']:
                raise ValueError('UID obligatorio')
            argumentos(m.get('op'), m.get('args'))
        except (ValueError, TypeError, AttributeError, UnicodeError) as e:
            log(f'descartado mensaje venenoso: {e}')
            if not AUTO_ACK:
                ch.basic_nack(tag, requeue=False)
            return
        ident = f"id={m.get('id')} uid={m['uid']}"
        marca = ' (REENTREGADO)' if metodo.redelivered else ''
        log(f"recibido {ident} op={m['op']}{marca}")
        log(f'procesando {ident}')
        # Mantener activo el heartbeat mientras se simula trabajo.
        conexion.sleep(TRABAJO_SEG)
        try:
            with repositorio() as remoto:
                resultado = remoto.ejecutar_cola(m['uid'], m['op'], m['args'])
        except (dominio.ErrorDominio, dominio.ErrorParametros, ValueError) as e:
            log(f'rechazado {ident}: {e}')
            if not AUTO_ACK:
                ch.basic_nack(tag, requeue=False)
            return
        except (CommunicationError, NamingError) as e:
            log(f'fallo remoto {ident}: {e}')
            conexion.sleep(2)
            if not AUTO_ACK:
                ch.basic_nack(tag, requeue=True)
            return
        if not AUTO_ACK:
            ch.basic_ack(tag)
        log(f'terminado {ident} -> {resultado}')

    canal.basic_consume(queue=COLA, on_message_callback=recibir, auto_ack=AUTO_ACK)
    log(f"esperando en '{COLA}', prefetch={PREFETCH}, auto_ack={AUTO_ACK}")
    try:
        canal.start_consuming()
    finally:
        if conexion.is_open:
            conexion.close()


if __name__ == '__main__':
    main()


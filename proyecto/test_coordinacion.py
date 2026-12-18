"""Pruebas del núcleo sin servicios externos: python -m unittest -v."""
import tempfile
import time
import unittest
import threading
from pathlib import Path
import dominio
from arriendos import CoordinadorRamas

class Pruebas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archivo = str(Path(self.tmp.name)/"tokens.sqlite")
        dominio.BASE_DATOS = str(Path(self.tmp.name)/"dominio.sqlite")
        dominio.iniciar()
        self.c = CoordinadorRamas(self.archivo, .18)

    def test_exclusion_y_otras_ramas(self):
        a=self.c.pedir("proyecto/main","a")
        self.assertEqual(self.c.pedir("proyecto/main","b",.01),0)
        otro=self.c.pedir("proyecto/dev","b")
        self.assertGreater(otro,a)
        self.assertFalse(self.c.liberar("proyecto/main","b",a))
        self.assertTrue(self.c.liberar("proyecto/main","a",a))
        self.assertGreater(self.c.pedir("proyecto/main","b"),otro)

    def test_fifo(self):
        a=self.c.pedir("r","a")
        orden=[]
        def entrar(n):
            t=self.c.pedir("r",n,1)
            if t:
                orden.append(n)
                self.c.liberar("r",n,t)
        b=threading.Thread(target=entrar,args=("b",)); b.start()
        while self.c.estado()["filas"].get("r") != 1: time.sleep(.001)
        c=threading.Thread(target=entrar,args=("c",)); c.start()
        while self.c.estado()["filas"].get("r") != 2: time.sleep(.001)
        self.c.liberar("r","a",a)
        b.join(); c.join()
        self.assertEqual(orden,["b","c"])

    def test_cerca_y_reinicio(self):
        t1=self.c.pedir("proyecto/main","a")
        time.sleep(.2)
        t2=self.c.pedir("proyecto/main","b")
        r=dominio.modificar("PUBLICAR_AUTO","nuevo","proyecto","main","nuevo",token=t2)
        with self.assertRaisesRegex(dominio.ErrorDominio,"TOKEN_OBSOLETO"):
            dominio.modificar("PUBLICAR_AUTO","viejo","proyecto","main","viejo",token=t1)
        self.assertEqual(dominio.clonar("proyecto","main")["head"],r["head"])
        self.assertFalse(self.c.liberar("proyecto/main","a",t1))
        self.assertEqual(self.c.estado()["vencidos"],1)
        reinicio=CoordinadorRamas(self.archivo,.18)
        self.assertEqual(reinicio.pedir("proyecto/main","c",.01),0)
        time.sleep(.19)
        self.assertGreater(reinicio.pedir("proyecto/main","c"),t2)
        dominio.iniciar()
        self.assertEqual(dominio.estado_cerca("proyecto","main"),t2)

    def test_push_deduplicacion_conflicto(self):
        self.assertEqual(dominio.modificar("PUSH","x","proyecto","main","uno",0,token=1)["head"],1)
        self.assertTrue(dominio.modificar("PUSH","x","proyecto","main","uno",0,token=2)["duplicado"])
        with self.assertRaisesRegex(dominio.ErrorDominio,"CONFLICTO"):
            dominio.modificar("PUSH","y","proyecto","main","dos",0,token=2)
        self.assertEqual(dominio.estado_cerca("proyecto","main"),1)
        self.assertEqual(dominio.modificar("PUSH","y","proyecto","main","dos",1,token=2)["head"],2)

    def test_tareas_cerca_y_outbox(self):
        dominio.registrar_tarea("t","proyecto","main","diferida")
        self.assertEqual(dominio.outbox_pendientes(),["t"])
        dominio.modificar("PUSH","x","proyecto","main","uno",0,token=2)
        with self.assertRaisesRegex(dominio.ErrorDominio,"TOKEN_OBSOLETO"):
            dominio.procesar_tarea("t",token=1)
        self.assertEqual(dominio.consultar_tarea("t")["estado"],"PENDIENTE")
        self.assertEqual(dominio.procesar_tarea("t",token=3)["estado"],"COMPLETADA")
        self.assertTrue(dominio.procesar_tarea("t",token=1)["duplicado"])
        self.assertEqual(len(dominio.historial("proyecto","main")["revisiones"]),3)

if __name__ == "__main__":
    unittest.main(verbosity=2)

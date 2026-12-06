"""Adversarial local HTTP checks; no external requests."""
import http.client
import socket
import sys
import time
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_py')]
import test_workbench as support
setUpModule=support.setUpModule
tearDownModule=support.tearDownModule


class SecurityHTTP(unittest.TestCase):
    def setUp(self):
        self.fixture=support.HTTPTests(methodName='test_static_ui_and_security_headers')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)

    def raw(self,headers,body=b'{}'):
        f=self.fixture;c=http.client.HTTPConnection('127.0.0.1',f.server.server_port,timeout=15)
        c.putrequest('POST','/api/runs',skip_host=True)
        for key,value in [('Host','127.0.0.1:'+str(f.server.server_port)),('Origin',f.server.origin),
            ('Authorization','Bearer '+f.server.token),('Content-Type','application/json')]+headers:c.putheader(key,value)
        c.endheaders(body);response=c.getresponse();data=response.read();c.close();return response.status,data

    def test_duplicate_authorization_header(self):
        self.assertEqual(self.raw([('Authorization','Bearer bad'),('Content-Length','2')])[0],400)

    def test_duplicate_content_length(self):
        self.assertEqual(self.raw([('Content-Length','2'),('Content-Length','999')])[0],400)

    def test_transfer_encoding_cannot_override_length(self):
        self.assertEqual(self.raw([('Content-Length','2'),('Transfer-Encoding','chunked')])[0],400)

    def test_duplicate_json_decision_fields(self):
        data=b'{"action":"build","action":"verify"}'
        self.assertEqual(self.raw([('Content-Length',str(len(data)))],data)[0],400)

    def test_oversized_body_is_rejected_before_read(self):
        self.assertEqual(self.raw([('Content-Length','16385')],b'')[0],400)

    def test_incomplete_body_times_out(self):
        started=time.monotonic();status,_=self.raw([('Content-Length','100')],b'{}')
        self.assertEqual(status,400);self.assertLess(time.monotonic()-started,13)

    def test_connection_budget(self):
        f=self.fixture;sockets=[]
        try:
            for _ in range(16):
                s=socket.create_connection(('127.0.0.1',f.server.server_port),timeout=3);s.sendall(b'G');sockets.append(s)
            deadline=time.monotonic()+3
            while f.server.slots._value and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(f.server.slots._value,0)
            with self.assertRaises((http.client.RemoteDisconnected,ConnectionResetError)):
                f.call('/api/meta')
        finally:
            for s in sockets:s.close()


if __name__=='__main__':unittest.main(verbosity=2)

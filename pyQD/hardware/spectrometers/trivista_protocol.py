import socket

class VistaControlClient():
    def __init__(self):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    
    def connect(self, port, ip='localhost', timeout_s=30):
        self.s.connect((ip, port))
        self.s.settimeout(timeout_s)
        # result should be 'VistaControl TCP/IP Server - ok'
        return self.readstring(1024)
 
    def close(self):
        self.s.close()
        
    def sendstring(self, command):
        self.s.sendall(command.encode('utf-8'))
 
    def readstring(self, bufferlength):
        data = self.s.recv(bufferlength)
        text = data.decode().replace('\r', '').replace('\n', '')
        return text
 
    def command(self, command):
        self.sendstring(command)
        return self.readstring(300000)
    
    def set_timeout(self, timeout_s=30):
        self.s.settimeout(timeout_s)
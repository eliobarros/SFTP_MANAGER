import paramiko

class SFTPClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ssh = None
        self.sftp = None

    def connect(self):
        self.ssh = paramiko.SSHClient()
        self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        key_file = str(self.cfg.get("key_file") or "").strip()
        pwd = str(self.cfg.get("password") or "").strip()
        port = int(self.cfg.get("port", 2201))  # Default para 2201 conforme a ESAQ
        
        if key_file:
            self.ssh.connect(
                hostname=self.cfg["host"],
                port=port,
                username=self.cfg["user"],
                key_filename=key_file,
                passphrase=pwd if pwd else None,
                allow_agent=False,
                look_for_keys=False,
                timeout=15
            )
        else:
            self.ssh.connect(
                hostname=self.cfg["host"],
                port=port,
                username=self.cfg["user"],
                password=pwd,
                allow_agent=False,
                look_for_keys=False,
                timeout=15
            )
            
        self.sftp = self.ssh.open_sftp()

    def listdir(self, path):
        try:
            return self.sftp.listdir_attr(path)
        except Exception:
            return []

    def download(self, remote_path, local_path):
        self.sftp.get(remote_path, local_path)

    def close(self):
        if self.sftp:
            self.sftp.close()
        if self.ssh:
            self.ssh.close()

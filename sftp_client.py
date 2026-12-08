import os
import paramiko


class DownloadCancelled(Exception):
    """Sinaliza o cancelamento intencional de um download."""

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

    def download(self, remote_path, local_path, callback=None):
        self.sftp.get(remote_path, local_path, callback=callback)

    def remote_size(self, remote_path):
        return int(self.sftp.stat(remote_path).st_size)

    def download_range(self, remote_path, local_path, offset, length,
                       callback=None, pause_event=None, cancel_event=None,
                       chunk_size=1024 * 1024):
        """Baixa uma faixa do arquivo remoto para um arquivo temporário."""
        os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)
        transferred = os.path.getsize(local_path) if os.path.exists(local_path) else 0
        if transferred > length:
            with open(local_path, "wb"):
                transferred = 0
        if callback:
            callback(transferred, length)
        if transferred == length:
            return transferred, False
        with self.sftp.open(remote_path, "rb") as remote_file:
            remote_file.seek(offset + transferred)
            with open(local_path, "ab") as local_file:
                while transferred < length:
                    if cancel_event is not None and cancel_event.is_set():
                        raise DownloadCancelled()
                    if pause_event is not None and pause_event.is_set():
                        if hasattr(pause_event, "should_return") and not pause_event.should_return():
                            import time
                            time.sleep(0.1)
                            continue
                        return transferred, True
                    data = remote_file.read(min(chunk_size, length - transferred))
                    if not data:
                        raise IOError("O servidor encerrou a seção antes do tamanho esperado")
                    local_file.write(data)
                    local_file.flush()
                    transferred += len(data)
                    if callback:
                        callback(transferred, length)
        return transferred, False

    def download_resumable(self, remote_path, local_path, callback=None,
                           pause_event=None, cancel_event=None,
                           chunk_size=1024 * 1024):
        """Baixa em blocos, preservando ``.part`` quando pausado.

        O arquivo definitivo só é publicado depois que todos os bytes foram
        recebidos. Isso evita que um arquivo incompleto seja confundido com um
        download concluído após uma reinicialização do aplicativo.
        """
        remote_size = int(self.sftp.stat(remote_path).st_size)
        partial_path = local_path + ".part"
        os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)

        offset = os.path.getsize(partial_path) if os.path.exists(partial_path) else 0
        if offset > remote_size:
            os.remove(partial_path)
            offset = 0

        if offset == remote_size:
            os.replace(partial_path, local_path)
            if callback:
                callback(remote_size, remote_size)
            return remote_size, remote_size, False

        if os.path.exists(local_path) and os.path.getsize(local_path) == remote_size:
            if callback:
                callback(remote_size, remote_size)
            return remote_size, remote_size, False

        with self.sftp.open(remote_path, "rb") as remote_file:
            if offset:
                remote_file.seek(offset)
            with open(partial_path, "ab") as local_file:
                transferred = offset
                if callback:
                    callback(transferred, remote_size)
                while transferred < remote_size:
                    if cancel_event is not None and cancel_event.is_set():
                        raise DownloadCancelled()
                    if pause_event is not None and pause_event.is_set():
                        if hasattr(pause_event, "should_return") and not pause_event.should_return():
                            import time
                            time.sleep(0.1)
                            continue
                        return transferred, remote_size, True
                    data = remote_file.read(min(chunk_size, remote_size - transferred))
                    if not data:
                        raise IOError("O servidor encerrou o arquivo antes do tamanho esperado")
                    local_file.write(data)
                    local_file.flush()
                    transferred += len(data)
                    if callback:
                        callback(transferred, remote_size)

        if transferred != remote_size:
            raise IOError(f"Tamanho recebido incorreto: {transferred} de {remote_size} bytes")
        os.replace(partial_path, local_path)
        return transferred, remote_size, False

    def close(self):
        if self.sftp:
            self.sftp.close()
        if self.ssh:
            self.ssh.close()

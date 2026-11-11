import os
from sftp_client import SFTPClient

def download_files(cfg, caminhos, destino, log=None, progress_cb=None):

    client = SFTPClient(cfg)
    client.connect()

    total = len(caminhos)
    erros = []

    for i, caminho in enumerate(caminhos, start=1):
        try:
            nome = os.path.basename(caminho)
            local_path = os.path.join(destino, nome)
            
            if progress_cb:
                progress_cb(i, total, nome)

            client.download(caminho, local_path)

            if log:
                log(f"[{i}/{total}] Baixado: {nome}")

        except Exception as e:
            erro_msg = f"{os.path.basename(caminho)}: {str(e)}"
            erros.append(erro_msg)
            if log:
                log(f"Erro ao baixar {caminho}: {e}")

    client.close()

    if erros:
        raise Exception("Alguns arquivos falharam:\n" + "\n".join(erros))

    if log:
        log("Download concluído")

    return [os.path.join(destino, os.path.basename(c)) for c in caminhos if os.path.basename(c) not in [e.split(":")[0] for e in erros]]

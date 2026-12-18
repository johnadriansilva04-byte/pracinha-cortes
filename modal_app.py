"""Motor no Modal: o mesmo FastAPI de worker_cortes, com ffmpeg e memória de sobra.

Deploy: `modal deploy modal_app.py`
Segredos: `modal secret create pracinha-cortes SUPABASE_URL=... SUPABASE_KEY=... CORTES_CHAVE=...`
"""

import modal

imagem = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install_from_requirements("requirements.txt")
    .workdir("/app")
    .add_local_dir(".", remote_path="/app")
)

app = modal.App("pracinha-cortes")


@app.function(
    image=imagem,
    timeout=900,
    cpu=2.0,
    memory=2048,
    min_containers=0,
    secrets=[modal.Secret.from_name("pracinha-cortes")],
)
@modal.asgi_app()
def motor():
    import worker_cortes

    return worker_cortes.app

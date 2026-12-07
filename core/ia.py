"""Resumen del negocio con IA (Gemini), opcional.

Solo se envían cifras agregadas (sin clientes ni datos personales). Si no
hay `GEMINI_API_KEY` o la llamada falla, la app usa el resumen local de
`core.analisis.resumen_local`, que nunca inventa cifras.
"""
from __future__ import annotations

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
MODELO_POR_DEFECTO = "gemini-flash-latest"

INSTRUCCIONES = (
    "Eres el asistente de un estanco (venta de licores, cerveza y bebidas) en Colombia. "
    "Con los datos agregados que siguen, escribe en español claro y cercano, para el dueño, "
    "un resumen de máximo 6 viñetas: cómo le fue, qué se vende más, a qué hora, qué pedir y una "
    "recomendación práctica. Usa solo las cifras dadas, en pesos con punto de miles ($1.250.000). "
    "No inventes datos. No des consejos legales ni tributarios."
)


class IAError(RuntimeError):
    pass


def resumen_gemini(
    datos: str,
    api_key: str,
    modelo: str = MODELO_POR_DEFECTO,
    session: requests.Session | None = None,
    timeout: int = 30,
) -> str:
    if not api_key:
        raise IAError("No hay GEMINI_API_KEY configurada.")
    http = session or requests.Session()
    body = {
        "systemInstruction": {"parts": [{"text": INSTRUCCIONES}]},
        "contents": [{"role": "user", "parts": [{"text": datos}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 800},
    }
    try:
        r = http.post(
            URL.format(modelo=modelo),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise IAError(f"Sin conexión con Gemini: {exc}") from exc
    if r.status_code != 200:
        raise IAError(f"Gemini respondió {r.status_code}.")
    try:
        partes = r.json()["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text", "") for p in partes).strip()
    except (KeyError, IndexError, ValueError) as exc:
        raise IAError("Respuesta de Gemini sin texto.") from exc
    if not texto:
        raise IAError("Respuesta de Gemini vacía.")
    return texto

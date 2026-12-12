# Cómo contribuir · Contributing

¡Gracias por tu interés en **Deep Media Downloader**! Toda ayuda cuenta: código, pruebas, traducciones, documentación, diseño o simplemente reportar un error.

*English below.*

## Español

1. Busca un issue con la etiqueta **`good first issue`** o **`help wanted`**, o abre uno nuevo describiendo lo que quieres hacer.
2. Comenta en el issue para que sepamos que estás trabajando en él.
3. Haz un *fork*, crea una rama (`git checkout -b fix/descripcion-corta`) y haz tus cambios.
4. Prepara el entorno:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt
```

5. Antes de abrir el Pull Request, comprueba que todo funciona:

```bash
python -m pytest -m "not network and not slow"
```

6. Abre el Pull Request contra `main` usando la plantilla. Explica **qué** cambia y **por qué**, y adjunta capturas o audio si afecta a la interfaz o al sonido.

**Normas**
- Commits pequeños y descriptivos (por ejemplo `fix: …`, `feat: …`, `docs: …`).
- No subas binarios, ejecutables, medios pesados, claves ni datos personales.
- No incluyas código o recursos de terceros con licencias incompatibles.
- Al contribuir aceptas que tu aporte se publique bajo la licencia del proyecto (ver `LICENSE`).
- Sigue el [Código de Conducta](CODE_OF_CONDUCT.md).

## English

1. Pick an issue labeled **`good first issue`** or **`help wanted`**, or open a new one describing what you'd like to do.
2. Comment on the issue so others know you're on it.
3. Fork, create a branch and make your changes. Set up the environment and run the checks shown above.
4. Open a Pull Request against `main` using the template. Spanish or English are both welcome.

By contributing you agree that your work is released under the project's license (see `LICENSE`) and that you follow the [Code of Conduct](CODE_OF_CONDUCT.md).

Questions? Open a Discussion or write to deepmapping.chiapas@gmail.com.

# Makers Tech ChatBot

Asistente de ventas inteligente para Makers Tech, construido con Streamlit, LangChain y Supabase.

## Requisitos

- Python 3.11
- [uv](https://github.com/astral-sh/uv) (gestor de paquetes ultrarrápido para Python)

## Instalación

1. **Clona el repositorio y entra a la carpeta del proyecto:**

   ```sh
   git clone <URL_DEL_REPOSITORIO>
   cd Reto_Makers
   ```

2. **Instala las dependencias y crea un entorno virtual con uv:**

   ```sh
   uv sync
   ```

   Esto instalará todas las dependencias listadas en `pyproject.toml` y creará un entorno virtual automáticamente.

3. **Activa el entorno virtual:**

   En Windows:

   ```sh
   .venv\Scripts\activate
   ```

   En macOS/Linux:

   ```sh
   source .venv/bin/activate
   ```

4. **Configura las variables de entorno**

   Asegúrate de tener el archivo `.env` con las variables necesarias (ya incluido en este proyecto).

## Ejecución

Para iniciar la aplicación ejecuta:

```sh
streamlit run app.py
```

Esto abrirá la interfaz web del chatbot en tu navegador.

## Notas

- El bot utiliza Supabase para la base de datos y envía correos de confirmación de compra.
- Asegúrate de tener configuradas correctamente las variables de entorno en `.env`.
- Si necesitas instalar `uv`, puedes hacerlo con:

  ```sh
  pip install uv
  ```

---

¡Listo! Ahora puedes usar el Makers Tech
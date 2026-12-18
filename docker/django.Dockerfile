# Ejecuta un servicio Django con Gunicorn. Se usa para pedidos_ms, pagos y fronted.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Los estáticos se reúnen al construir. Las claves de esta línea son de relleno y no quedan en la imagen.
RUN JWT_SECRET=relleno-solo-para-construir-la-imagen-0000 DJANGO_SECRET_KEY=relleno \
    python manage.py collectstatic --noinput >/dev/null
RUN useradd --system --create-home ferremas && mkdir -p /datos && chown ferremas /datos
USER ferremas
ARG WSGI
ENV WSGI=${WSGI}
# createcachetable: tabla para el límite de intentos (en los servicios sin caché en base de datos no hace nada)
CMD python manage.py migrate --noinput && python manage.py createcachetable && \
    exec gunicorn "$WSGI" --bind 0.0.0.0:8000 --workers 2

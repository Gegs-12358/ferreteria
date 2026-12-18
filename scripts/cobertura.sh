#!/usr/bin/env bash
# Corre las pruebas de los cinco servicios y muestra cuánto código cubren.
# Requiere los contenedores levantados: docker compose up -d --wait
#
# Python: coverage no viene en las imágenes; se instala solo en el contenedor que está corriendo
# (se pierde al reconstruirlo). Java: corre mvn test en un contenedor de Maven sobre una copia del código,
# así no quedan archivos de root en tu carpeta.
set -euo pipefail
cd "$(dirname "$0")/.."

linea() { printf '%-12s %8s\n' "$1" "$2"; }
linea "Servicio" "Líneas"

for servicio in fronted pedidos pagos; do
    porcentaje=$(docker compose exec -T -e COVERAGE_FILE=/tmp/.coverage "$servicio" sh -c '
        pip install -q --user --disable-pip-version-check coverage==7.18.0 >/dev/null 2>&1
        if ! python -m coverage run manage.py test --noinput -v 0 >/tmp/pruebas.txt 2>&1; then
            cat /tmp/pruebas.txt >&2; exit 1
        fi
        python -m coverage report --format=total --precision=1') || { echo "Fallaron las pruebas de $servicio" >&2; exit 1; }
    linea "$servicio" "$porcentaje %"
done

for servicio in auth productos; do
    porcentaje=$(docker run --rm -v "$PWD/$servicio":/codigo:ro -v ferremas-m2:/root/.m2 \
        maven:3.9-eclipse-temurin-17 sh -c '
        cp -r /codigo /app && cd /app && rm -rf target
        if ! mvn -B -q test >/tmp/pruebas.txt 2>&1; then tail -60 /tmp/pruebas.txt >&2; exit 1; fi
        # jacoco.csv: columnas 8 y 9 = líneas sin cubrir y cubiertas
        awk -F, "NR>1 {m+=\$8; c+=\$9} END {printf \"%.1f\", 100*c/(m+c)}" target/site/jacoco/jacoco.csv') \
        || { echo "Fallaron las pruebas de $servicio" >&2; exit 1; }
    linea "$servicio" "$porcentaje %"
done

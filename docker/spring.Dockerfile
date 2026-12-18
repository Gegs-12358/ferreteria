# Compila y ejecuta un servicio Spring Boot. Se usa para auth y productos.
FROM maven:3.9-eclipse-temurin-17 AS compilacion
WORKDIR /app
COPY pom.xml .
RUN mvn -B -q dependency:go-offline
COPY src ./src
RUN mvn -B -q package -DskipTests

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=compilacion /app/target/*.jar app.jar
RUN useradd --system --create-home ferremas && mkdir -p uploads && chown ferremas uploads
USER ferremas
ENTRYPOINT ["java", "-jar", "app.jar"]

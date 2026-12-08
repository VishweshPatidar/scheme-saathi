# Two stages: a JDK image builds the jar, a smaller JRE image runs it.

FROM eclipse-temurin:21-jdk AS build
WORKDIR /src
# Copy the build files first so the dependency download is cached until pom.xml changes.
COPY mvnw pom.xml ./
COPY .mvn .mvn
RUN chmod +x mvnw && ./mvnw -q dependency:go-offline
COPY src src
# Tests run on the host (mvnw verify); they need Docker, which isn't available inside this build.
RUN ./mvnw -q -DskipTests package && cp target/backend-*.jar /app.jar

FROM eclipse-temurin:21-jre
# Run as an unprivileged user, not root.
RUN useradd --system --uid 10001 app
USER app
WORKDIR /app
COPY --from=build /app.jar app.jar
# Size the heap from the container memory limit (set in docker-compose.yml), not the host's RAM.
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-jar", "app.jar"]

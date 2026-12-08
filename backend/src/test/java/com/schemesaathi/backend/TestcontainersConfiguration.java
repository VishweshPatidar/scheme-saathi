package com.schemesaathi.backend;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * Starts the same Postgres + pgvector image as docker-compose.yml for tests.
 * {@code @ServiceConnection} points the app's DataSource at this container, so tests never touch a local DB.
 * Needs Docker Desktop running.
 */
@TestConfiguration(proxyBeanMethods = false)
public class TestcontainersConfiguration {

	static final DockerImageName PGVECTOR = DockerImageName.parse("pgvector/pgvector:pg16")
			.asCompatibleSubstituteFor("postgres");

	@Bean
	@ServiceConnection
	PostgreSQLContainer postgres() {
		return new PostgreSQLContainer(PGVECTOR);
	}
}

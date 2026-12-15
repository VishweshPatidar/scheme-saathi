package com.schemesaathi.backend.rag;

import java.net.http.HttpClient;
import java.time.Duration;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

@Configuration
@EnableConfigurationProperties(RagProperties.class)
class RagConfig {

	/** rag-service is on the same machine/network: if it can't even accept a connection in 5 s, it's down. */
	private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(5);

	private static final Duration RETRY_PAUSE = Duration.ofSeconds(1);

	@Bean
	RagClient ragClient(RagProperties props) {
		HttpClient http = HttpClient.newBuilder().connectTimeout(CONNECT_TIMEOUT).build();
		JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(http);
		factory.setReadTimeout(props.timeout());
		return new RagClient(RestClient.builder().baseUrl(props.baseUrl()).requestFactory(factory).build(), RETRY_PAUSE);
	}
}

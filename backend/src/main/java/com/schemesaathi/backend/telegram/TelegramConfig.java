package com.schemesaathi.backend.telegram;

import java.net.http.HttpClient;
import java.time.Duration;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import com.schemesaathi.backend.bot.UpdateRouter;

@Configuration
@EnableConfigurationProperties(TelegramProperties.class)
class TelegramConfig {

	private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(10);
	/** Extra time on top of the long-poll window before a call counts as hung. */
	private static final Duration READ_TIMEOUT_MARGIN = Duration.ofSeconds(10);

	@Bean
	TelegramClient telegramClient(TelegramProperties props) {
		// JDK HttpClient: built into Java 21, so no extra HTTP library is needed.
		HttpClient http = HttpClient.newBuilder().connectTimeout(CONNECT_TIMEOUT).build();
		JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(http);
		factory.setReadTimeout(props.pollTimeout().plus(READ_TIMEOUT_MARGIN));
		RestClient rest = RestClient.builder()
				.baseUrl(props.baseUrl())
				.requestFactory(factory)
				.build();
		return new TelegramClient(rest, props.botToken());
	}

	@Bean
	TelegramPoller telegramPoller(TelegramClient client, UpdateRouter router, TelegramProperties props) {
		return new TelegramPoller(client, router, props);
	}
}

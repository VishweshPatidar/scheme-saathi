package com.schemesaathi.backend;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

// The full app now needs a database, so this is an integration test (Docker required).
// Blank token so the test never polls real Telegram, even if TELEGRAM_BOT_TOKEN is set locally.
@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class BackendApplicationIT {

	@Test
	void contextLoads() {
	}

}

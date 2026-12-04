package com.schemesaathi.backend;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;

// Blank token so the test never polls real Telegram, even if TELEGRAM_BOT_TOKEN is set locally.
@SpringBootTest(properties = "saathi.telegram.bot-token=")
class BackendApplicationTests {

	@Test
	void contextLoads() {
	}

}

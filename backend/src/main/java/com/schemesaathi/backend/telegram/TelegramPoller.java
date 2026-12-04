package com.schemesaathi.backend.telegram;

import java.time.Duration;
import java.util.List;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.SmartLifecycle;

import com.schemesaathi.backend.bot.UpdateRouter;
import com.schemesaathi.backend.telegram.dto.Update;

/**
 * Background long-polling loop. Spring starts it after the app is ready and stops it on shutdown
 * ({@link SmartLifecycle}). It runs on one virtual thread, which is cheap even while it waits
 * 30 seconds for Telegram.
 *
 * <p>Delivery is at-most-once: the offset moves past an update before it is handled, so an update
 * that crashes the handler is not retried forever. The offset lives in memory only, so after a
 * restart Telegram may resend updates that were not yet confirmed.
 */
public class TelegramPoller implements SmartLifecycle {

	private static final Logger log = LoggerFactory.getLogger(TelegramPoller.class);

	private final TelegramClient client;
	private final UpdateRouter router;
	private final TelegramProperties props;
	private final Duration initialBackoff;
	private final Duration maxBackoff;

	private volatile boolean running;
	private volatile Thread thread;
	private long offset;

	public TelegramPoller(TelegramClient client, UpdateRouter router, TelegramProperties props) {
		this(client, router, props, Duration.ofSeconds(1), Duration.ofSeconds(30));
	}

	/** Shorter backoffs let tests run fast. */
	TelegramPoller(TelegramClient client, UpdateRouter router, TelegramProperties props,
			Duration initialBackoff, Duration maxBackoff) {
		this.client = client;
		this.router = router;
		this.props = props;
		this.initialBackoff = initialBackoff;
		this.maxBackoff = maxBackoff;
	}

	@Override
	public void start() {
		if (!props.hasToken()) {
			log.warn("TELEGRAM_BOT_TOKEN is not set; Telegram polling is disabled");
			return;
		}
		running = true;
		thread = Thread.ofVirtual().name("telegram-poller").start(this::pollLoop);
		log.info("Telegram polling started (timeout {}s)", props.pollTimeout().toSeconds());
	}

	@Override
	public void stop() {
		running = false;
		Thread t = thread;
		if (t == null) {
			return;
		}
		t.interrupt(); // wakes a waiting getUpdates call or backoff sleep
		try {
			t.join(Duration.ofSeconds(5));
		}
		catch (InterruptedException e) {
			Thread.currentThread().interrupt();
		}
		log.info("Telegram polling stopped");
	}

	@Override
	public boolean isRunning() {
		return running;
	}

	boolean isThreadAlive() {
		Thread t = thread;
		return t != null && t.isAlive();
	}

	private void pollLoop() {
		Duration backoff = initialBackoff;
		int timeoutSeconds = (int) props.pollTimeout().toSeconds();
		while (running) {
			List<Update> updates;
			try {
				updates = client.getUpdates(offset, timeoutSeconds);
			}
			catch (TelegramApiException e) {
				if (!running) {
					return; // interrupted by stop()
				}
				logPollFailure(e, backoff);
				if (!sleep(backoff)) {
					return;
				}
				backoff = min(backoff.multipliedBy(2), maxBackoff);
				continue;
			}
			backoff = initialBackoff;
			for (Update update : updates) {
				offset = Math.max(offset, update.updateId() + 1);
				dispatch(update);
			}
		}
	}

	private void dispatch(Update update) {
		try {
			router.handle(update);
		}
		catch (RuntimeException e) {
			// One bad update must not stop the bot. Message text is not logged (privacy).
			log.error("Failed to handle update {}: {}", update.updateId(), e.toString());
		}
	}

	private void logPollFailure(TelegramApiException e, Duration backoff) {
		switch (e.status()) {
			case 401 -> log.error("Telegram rejected the bot token (HTTP 401). Check TELEGRAM_BOT_TOKEN. Retrying in {}", backoff);
			case 409 -> log.error("Another process is polling with this bot token (HTTP 409). "
					+ "Run only one backend instance. Retrying in {}", backoff);
			default -> log.warn("{}; retrying in {}", e.getMessage(), backoff);
		}
	}

	/** @return false if interrupted (shutting down) */
	private static boolean sleep(Duration d) {
		try {
			Thread.sleep(d);
			return true;
		}
		catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			return false;
		}
	}

	private static Duration min(Duration a, Duration b) {
		return a.compareTo(b) <= 0 ? a : b;
	}
}

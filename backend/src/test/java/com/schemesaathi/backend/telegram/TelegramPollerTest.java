package com.schemesaathi.backend.telegram;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.time.Duration;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;

import com.schemesaathi.backend.bot.UpdateRouter;
import com.schemesaathi.backend.telegram.dto.Update;

class TelegramPollerTest {

	private final TelegramClient client = mock(TelegramClient.class);
	private final UpdateRouter router = mock(UpdateRouter.class);
	private final TelegramProperties props =
			new TelegramProperties("123:tok", "http://unused", Duration.ofSeconds(30));
	private TelegramPoller poller;

	@AfterEach
	void stopPoller() {
		if (poller != null) {
			poller.stop();
		}
	}

	@Test
	void survivesApiErrorThenHandlesUpdatesAndAdvancesOffset() throws Exception {
		Update first = Update.ofMessage(10, null);
		Update second = Update.ofMessage(11, null);
		CountDownLatch thirdPoll = new CountDownLatch(1);
		when(client.getUpdates(anyLong(), anyInt()))
				.thenThrow(new TelegramApiException("getUpdates", 502, "Bad Gateway"))
				.thenReturn(List.of(first, second))
				.thenAnswer(invocation -> blockLikeLongPoll(thirdPoll));
		// A handler crash on one update must not stop the loop or block the next update.
		doThrow(new IllegalStateException("boom")).when(router).handle(first);

		poller = fastPoller(props);
		poller.start();

		assertThat(thirdPoll.await(2, TimeUnit.SECONDS)).as("poller reached third poll").isTrue();
		verify(router).handle(first);
		verify(router).handle(second);
		InOrder order = inOrder(client);
		order.verify(client, times(2)).getUpdates(0L, 30);
		order.verify(client).getUpdates(12L, 30); // last update id + 1 confirms both updates
	}

	@Test
	void stopEndsThePollingThread() throws Exception {
		CountDownLatch polling = new CountDownLatch(1);
		when(client.getUpdates(anyLong(), anyInt())).thenAnswer(invocation -> blockLikeLongPoll(polling));

		poller = fastPoller(props);
		poller.start();
		assertThat(polling.await(2, TimeUnit.SECONDS)).isTrue();

		poller.stop();

		assertThat(poller.isRunning()).isFalse();
		assertThat(poller.isThreadAlive()).isFalse();
	}

	@Test
	void doesNotPollWithoutToken() {
		poller = fastPoller(new TelegramProperties("", "http://unused", Duration.ofSeconds(30)));

		poller.start();

		assertThat(poller.isRunning()).isFalse();
		verifyNoInteractions(client);
	}

	private TelegramPoller fastPoller(TelegramProperties properties) {
		return new TelegramPoller(client, router, properties, Duration.ofMillis(10), Duration.ofMillis(50));
	}

	/** Simulates Telegram holding the request open; an interrupt surfaces like the real client's error. */
	private static List<Update> blockLikeLongPoll(CountDownLatch entered) {
		entered.countDown();
		try {
			Thread.sleep(Duration.ofSeconds(10));
		}
		catch (InterruptedException e) {
			throw new TelegramApiException("getUpdates", 0, "network error (interrupted)");
		}
		return List.of();
	}
}

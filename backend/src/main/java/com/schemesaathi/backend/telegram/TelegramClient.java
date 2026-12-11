package com.schemesaathi.backend.telegram;

import java.util.List;
import java.util.Map;

import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.MediaType;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import com.schemesaathi.backend.telegram.dto.TelegramResponse;
import com.schemesaathi.backend.telegram.dto.Update;

/**
 * Minimal Telegram Bot API client: only the methods the bot needs.
 * Every failure becomes a {@link TelegramApiException} that is safe to log.
 */
public class TelegramClient {

	private static final ParameterizedTypeReference<TelegramResponse<List<Update>>> UPDATES =
			new ParameterizedTypeReference<>() {
			};
	private static final ParameterizedTypeReference<TelegramResponse<Object>> ANY =
			new ParameterizedTypeReference<>() {
			};

	private final RestClient rest;
	private final String token;

	/** @param rest a RestClient whose base URL is the Bot API root, e.g. https://api.telegram.org */
	public TelegramClient(RestClient rest, String token) {
		this.rest = rest;
		this.token = token;
	}

	/**
	 * Long-polls for new messages and button taps. Telegram holds the call open for up to {@code timeoutSeconds}
	 * and returns early as soon as one arrives.
	 *
	 * @param offset id of the first update to return; passing lastId + 1 confirms everything before it
	 */
	public List<Update> getUpdates(long offset, int timeoutSeconds) {
		Map<String, Object> body = Map.of(
				"offset", offset,
				"timeout", timeoutSeconds,
				"allowed_updates", List.of("message", "callback_query"));
		List<Update> result = call("getUpdates", body, UPDATES).result();
		return result == null ? List.of() : result;
	}

	public void sendMessage(long chatId, String text) {
		call("sendMessage", Map.of("chat_id", chatId, "text", text), ANY);
	}

	/**
	 * Sends text in Telegram's HTML mode (allows tags like {@code <b>}). The caller must escape {@code < > &}.
	 * Link previews are off: a big preview card for the first source would push the answer off the screen.
	 */
	public void sendHtml(long chatId, String html) {
		call("sendMessage", Map.of("chat_id", chatId, "text", html, "parse_mode", "HTML",
				"link_preview_options", Map.of("is_disabled", true)), ANY);
	}

	/** Sends plain text with buttons under it, one button per row (long Hindi labels get cut off side by side). */
	public void sendButtons(long chatId, String text, List<InlineButton> buttons) {
		List<List<Map<String, String>>> rows = buttons.stream()
				.map(b -> List.of(Map.of("text", b.text(), "callback_data", b.data())))
				.toList();
		call("sendMessage", Map.of("chat_id", chatId, "text", text,
				"reply_markup", Map.of("inline_keyboard", rows)), ANY);
	}

	/** Tells Telegram the tap was received. Without this the button keeps showing a loading spinner. */
	public void answerCallbackQuery(String callbackQueryId) {
		call("answerCallbackQuery", Map.of("callback_query_id", callbackQueryId), ANY);
	}

	/** Shows "typing..." in the chat for up to 5 seconds, or until the bot's next message arrives. */
	public void sendChatAction(long chatId, String action) {
		call("sendChatAction", Map.of("chat_id", chatId, "action", action), ANY);
	}

	private <T> TelegramResponse<T> call(String method, Object body,
			ParameterizedTypeReference<TelegramResponse<T>> type) {
		TelegramResponse<T> response;
		try {
			response = rest.post()
					// Token goes in the literal path, not as a {variable}: variables are strictly
					// encoded, which would turn the token's ':' into %3A.
					.uri("/bot" + token + "/{method}", method)
					.contentType(MediaType.APPLICATION_JSON)
					.body(body)
					.retrieve()
					.body(type);
		}
		catch (RestClientResponseException e) {
			// 4xx/5xx: Telegram usually sends {"ok":false,"description":"..."}; the description is safe to log.
			throw new TelegramApiException(method, e.getStatusCode().value(), describe(e));
		}
		catch (RestClientException e) {
			// Network error or timeout. Spring's message includes the full URL (with the token),
			// so log only the exception type.
			throw new TelegramApiException(method, 0, "network error (" + e.getClass().getSimpleName() + ")");
		}
		if (response == null || !response.ok()) {
			int status = response == null || response.errorCode() == null ? 0 : response.errorCode();
			throw new TelegramApiException(method, status,
					response == null ? "empty response" : response.description());
		}
		return response;
	}

	private static String describe(RestClientResponseException e) {
		try {
			TelegramResponse<?> error = e.getResponseBodyAs(TelegramResponse.class);
			return error == null ? null : error.description();
		}
		catch (RuntimeException ignored) {
			return null; // body was not Telegram JSON (e.g. a proxy error page)
		}
	}
}

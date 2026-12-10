package com.schemesaathi.backend.log;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.HexFormat;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Turns a Telegram user id into a stable, non-reversible reference for logs: "hmac:3f9a...".
 *
 * <p>HMAC-SHA256 is a "keyed fingerprint". The same id with the same secret always gives the same reference,
 * so the logs can count one user's questions (rate limits, /delete). Without the secret nobody can work back
 * to the id. A plain SHA-256 would not be enough: Telegram ids are just numbers, so anyone could hash every
 * possible id and find a match. Built into Java ({@code javax.crypto}), no extra library.
 */
public class UserRef {

	private static final String ALGORITHM = "HmacSHA256";

	private final SecretKeySpec key;

	public UserRef(String secret) {
		if (secret == null || secret.isBlank()) {
			throw new IllegalArgumentException("secret must not be blank");
		}
		this.key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), ALGORITHM);
	}

	public String of(long userId) {
		try {
			Mac mac = Mac.getInstance(ALGORITHM); // not thread-safe, so a new one per call (cheap)
			mac.init(key);
			byte[] digest = mac.doFinal(Long.toString(userId).getBytes(StandardCharsets.UTF_8));
			return "hmac:" + HexFormat.of().formatHex(digest);
		}
		catch (GeneralSecurityException e) {
			throw new IllegalStateException("HmacSHA256 unavailable", e); // every Java 21 JDK has it
		}
	}

	@Override
	public String toString() {
		return "UserRef[secret=***]";
	}
}

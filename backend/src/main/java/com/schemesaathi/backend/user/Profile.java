package com.schemesaathi.backend.user;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * What a user chose to tell us with /profile: broad groups only, each one optional (null = not given).
 * It is sent to rag-service with every question, so the field names must match {@code Profile} in
 * rag-service/app/models.py, which rejects unknown fields.
 *
 * @param ageBand    e.g. "41-50"
 * @param occupation e.g. "farmer"
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record Profile(@JsonProperty("age_band") String ageBand, String occupation) {

	public static final Profile EMPTY = new Profile(null, null);

	// Not named isEmpty(): Jackson would treat that as a field called "empty" and send it.
	public boolean hasAnswers() {
		return ageBand != null || occupation != null;
	}
}

package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/** @param type "private", "group", "supergroup" or "channel" */
@JsonIgnoreProperties(ignoreUnknown = true)
public record Chat(long id, String type) {

	public boolean isPrivate() {
		return "private".equals(type);
	}
}

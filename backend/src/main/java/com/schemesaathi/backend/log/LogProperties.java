package com.schemesaathi.backend.log;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/** @param hmacSecret LOG_HMAC_SECRET: the key for {@link UserRef}. Changing it later breaks the link to old rows. */
@ConfigurationProperties("saathi.log")
public record LogProperties(@DefaultValue("") String hmacSecret) {

	@Override
	public String toString() {
		return "LogProperties[hmacSecret=***]";
	}
}

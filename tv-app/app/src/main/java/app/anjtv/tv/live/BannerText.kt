package app.anjtv.tv.live

import app.anjtv.tv.data.Channel
import app.anjtv.tv.data.Program
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

/**
 * The channel banner's lines (REQ-018). Times are shown in the TV's own time zone and clock
 * style: the API stays UTC, but a viewer reads a cable banner in local time.
 */
data class BannerText(val channel: String, val title: String, val times: String) {
    override fun toString() = "$channel | $title | $times"

    companion object {
        fun of(channel: Channel, program: Program?, zone: ZoneId = ZoneId.systemDefault(),
               locale: Locale = Locale.getDefault()): BannerText {
            val clock = DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale).withZone(zone)
            val times = program?.let { "${clock.format(Instant.parse(it.startTime))} – ${clock.format(Instant.parse(it.endTime))}" }
            return BannerText("${channel.number}  ${channel.name}", program?.title ?: "", times ?: "")
        }
    }
}

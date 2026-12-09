# ios-to-sailfish

A Python3/QML SailfishOS app to ease migration from iOS to SailfishOS, building on [ios-backup-core](https://github.com/charleswest775/ios-backup-core) for better iOS backup handling.

## Supported data

  * MMS attachments and text, as JSON
  * Pictures and videos
  * SMS messages, as a JSON file for import with commhistory-tool
  * Podcasts, as an OPML file compatible with podcasts apps such as gPodder and AntennaPod
  * Voice memos, as-is
  * User files, as-is
  * Loyalty cards from Fira, as a JSON file for Sailcards
  * Calendar events, as a single .ics file
  * Notes, as text files (1 file per note)
  * Call history (only available in encrypted backups), as a JSON file for import with commhistory-tool
  * Browser history
  
## NOT supported data

  * Everything in Apple Wallet
  * Contacts (use iPhone export function to get them as .vcf)
  * WLAN credentials
  * Reminders, unless they have a date set in which case they will appear in the Calendar data

## Requirements

  * Python 3.x, currently developed with 3.14 but should support versions from 3.10 as well
  * A (preferably unencrypted) backup of your phone, made for example with iTunes

## License

GPL v3 or above, see LICENSE file for the full text

Logo: own work based on 2 existing SVG files under CC0 license from OpenClipart (for the seed) and funkyfoodscience (for the rest of the apple)

## Extra credits

  * gpodder (GPLv3): inspiration for the original OPML export logic, now superseded by ios-backup-core code, and for the integration of Python dependencies
  * https://github.com/soyersoyer/ios-sms-export-to-sailfish for the SMS export code

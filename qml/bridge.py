# -*- coding: utf-8 -*-
#
# ios-to-sailfish - A collection of Python scripts to easily migrate from iOS to SailfishOS
# Copyright (c) 2026 G. Baudic
#
# ios-to-sailfish is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# ios-to-sailfish is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

import os
import shutil
import re
import logging
import json
import sys
import sqlite3
import time
import subprocess
from pathlib import Path
try:
    import pyotherside
except ImportError:
    pyotherside = None
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'ios-backup-core', 'src'))
from ios_backup_core.backup import BackupReader, LocalBackupAccessor, open_local_backup
from ios_backup_core.extractors.photos import PhotoExtractor
from ios_backup_core.extractors.podcasts import podcasts_to_opml
from ios_backup_core.extractors.calendar_events import events_to_ics
from ios_backup_core.extractors.voicemail import VoicemailExtractor
from ios_backup_core.contacts import ContactResolver


reader = None
accessor = None
home = Path.home()
notes = dict()
photos = dict()
events = dict()
calls = dict()
contacts = dict()
podcasts = dict()
loyalty_db = None
messages = dict()
voicemail = dict()
voice_memos = list()
docs = list()
backup_dir = ""

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

fh = logging.FileHandler(os.path.join(home, 'appleseed.log'), encoding='utf-8')
fh.setLevel(logging.DEBUG)
ch = logging.StreamHandler()
ch.setLevel(logging.DEBUG)

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

fh.setFormatter(formatter)
ch.setFormatter(formatter)

# add handlers to logger
logger.addHandler(fh)
logger.addHandler(ch)


def open_backup(path, password=None):
    global reader, accessor, backup_dir
    try:
        backup_dir = path
        accessor = open_local_backup(path, password)
        reader = BackupReader(accessor)
        logger.info('Successfully opened backup %s with%s password', path, '' if password else 'out')
    except ValueError as e:
        msg = e.args[0]
        if 'Not a valid backup' in msg:
            logger.error(msg)
            if pyotherside:
                pyotherside.send('not-a-backup')
        elif 'Backup is encrypted' in msg:
            logger.error(msg)
            if pyotherside:
                pyotherside.send('encrypted-backup')
        elif 'Failed to decrypt' in msg:
            logger.error(msg)
            if pyotherside:
                pyotherside.send('decryption-error')


def export_notes(dry_run=False):
    global notes
    if dry_run:
        notes = reader.notes()
        if pyotherside:
            pyotherside.send('analysis-complete', 'notes', len(notes['notes']))
        logger.info('Found %d notes', len(notes['notes']))
    else:
        i = 0
        for note in notes['notes']:
            filename = note['note_id']
            if not note['title'] == 'Untitled':
                # Use note title as file name if one is given
                filename = note['title']
            logger.info('Write note %d (%s) to file', i, filename)
            with open(os.path.join(home, 'Documents', f'{filename}.txt'), 'w', encoding='utf-8') as f:
                f.write(note['body'])
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'notes', i)
        logger.info('All notes written')


def export_podcasts(dry_run=False):
    global podcasts
    if dry_run:
        podcasts = reader.podcasts()
        if pyotherside:
            pyotherside.send('analysis-complete', 'podcasts', len(podcasts['podcasts']))
        logger.info('Found %d podcasts', len(podcasts['podcasts']))
    else:
        opml = podcasts_to_opml(podcasts['podcasts'])
        with open(os.path.join(home, 'Downloads', 'podcasts.opml'), 'w', encoding='utf-8') as f:
            f.write(opml)
        logger.info('Wrote podcasts to podcasts.opml')
        if pyotherside:
            pyotherside.send('migration-progress', 'podcasts', len(podcasts['podcasts']))


def export_calendar(dry_run=False):
    global events
    if dry_run:
        events = reader.calendar_events()
        if pyotherside:
            pyotherside.send('analysis-complete', 'events', len(events['events']))
        logger.info('Found %d events', len(events['events']))
    else:
        with open(os.path.join(home, "events.ics"), mode="w", encoding="utf-8", newline="") as f:
            f.write(events_to_ics(events['events']))
        if pyotherside:
            pyotherside.send('migration-progress', 'events', len(events['events']))
        logger.info('Wrote %d events', len(events['events']))


def export_loyalty(dry_run=False):
    global loyalty_db
    records = 0
    if dry_run:
        loyalty_db = accessor.get_file('Wallet.sqlite', 'AppDomainGroup-group.fira.app')
        # This is an app-specific db, which in most cases will not be there: handle this gracefully
        if loyalty_db:
            conn = sqlite3.connect(loyalty_db)
            conn.row_factory = sqlite3.Row

            try:
                cursor = conn.execute(
                    'SELECT count(*) as count FROM ZCDCARDENTITY')

                for row in cursor:
                    records = row['count']
            finally:
                conn.close()
        else:
            logger.warning('No database found for Fira. This is normal if you do not use this app')
        if pyotherside:
            pyotherside.send('analysis-complete', 'loyalty', records)
        logger.info(f'Found {records} loyalty records')
    else:
        if loyalty_db:
            conn = sqlite3.connect(loyalty_db)
            conn.row_factory = sqlite3.Row

            handles = dict()
            handles["cards"] = list()
            handles["version"] = 1

            try:
                cursor = conn.execute(
                    'SELECT ZCODEMESSAGE as code, lower(ZCODETYPE) as code_type, ZSLUG as name FROM ZCDCARDENTITY')

                for row in cursor:
                    card = dict()
                    card["name"] = row["name"]
                    card["color"] = "#000000"
                    card["code"] = row["code"]

                    card["code_type"] = row["code_type"].split('.')[-1].replace('-', '')
                    if card["code_type"] == "qrcode":
                        card["code_type"] = "qr"
                    card["created_at"] = round(time.time() * 1000)  # millisecond timestamp

                    handles["cards"].append(card)
                    records += 1
            finally:
                conn.close()

            with open(os.path.join(home, 'sailcards.json'), 'w', encoding='utf-8') as outfile:
                json.dump(handles, outfile, indent=4)

            if pyotherside:
                pyotherside.send('migration-progress', 'loyalty', records)
            logger.info(f'Exported {records} loyalty records')
        else:
            logger.warning('No loyalty cards to export')


def migrate_call_history(dry_run=False):
    global calls
    if dry_run:
        calls = reader.calls()
        if pyotherside:
            pyotherside.send('analysis-complete', 'calls', calls['total'])
        logger.info('Found %d calls', calls['total'])
    else:
        # read everything
        calls = reader.calls(offset=0, limit=calls['total'])
        calls_ch = list()
        temp_dict = dict()

        # Write JSON
        with open(os.path.join(home, 'calllogs.json'), mode='w', encoding='utf-8') as f:
            json.dump(calls_ch, f, indent=4)

        # Import it if running on device
        if pyotherside:
            subprocess.run('commhistory-tool import-json ~/calllogs.json', shell=True)
            subprocess.run('pkill voicecall-ui', shell=True)


def migrate_contacts(dry_run=False):
    global contacts
    if dry_run:
        resolver = ContactResolver()
        contacts = resolver.list_contacts(accessor)
        logger.debug(contacts)
        if pyotherside:
            pyotherside.send('analysis-complete', 'contacts', len(contacts['contacts']))
        logger.info('Found %d contacts', len(contacts['contacts']))
    else:
        pass
    pass


def migrate_messages(dry_run=False):
    global messages
    if dry_run:
        messages = reader.messages()
        msg_count = sum([c['message_count'] for c in messages['conversations']])
        if pyotherside:
            pyotherside.send('analysis-complete', 'messages', msg_count)
        logger.info('Found %d messages', msg_count)
    else:
        json_messages = list()

        for c in messages['conversations']:
            pass

        # Write JSON
        with open(os.path.join(home, 'messages.json'), mode='w', encoding='utf-8') as f:
            json.dump(json_messages, f, indent=4)

        # Import SMS through commhistory-
        if pyotherside:
            subprocess.run('commhistory-tool import-json ~/messages.json', shell=True)
            subprocess.run('pkill jolla-messages', shell=True)

    pass


def migrate_pictures_and_videos(dry_run=False):
    global photos
    if dry_run:
        media_extractor = PhotoExtractor()
        photos = media_extractor.list_photos(accessor)
        if pyotherside:
            pyotherside.send('analysis-complete', 'media', photos['total'])
        logger.info('Found %d media files', photos['total'])
    else:
        i = 0
        for media in photos['photos']:
            if not pyotherside and i > 20:  # Debug condition
                break
            source_path = accessor.locate_file(media['file_hash'])

            destination_path = os.path.join(home,
                'Movies' if media['kind'] == 'video' else 'Pictures',
                'Camera',
                media['filename']
            )

            logger.info('Copy %s to %s', source_path, destination_path)
            shutil.copy2(source_path, destination_path)
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'media', i)
        logger.info('Media migration complete')


def migrate_user_docs(dry_run=False):
    global docs
    if dry_run:
        docs = list()
        docs.extend(accessor.list_files(path_like='File Provider Storage/%'))
        if pyotherside:
            pyotherside.send('analysis-complete', 'documents', len(docs))
        logger.debug(docs)
        logger.info('Found %d documents', len(docs))
    else:
        i = 0
        for doc in docs:
            src = accessor.get_file(doc['path'], doc['domain'])
            if src:
                filename = os.path.basename(doc['path'])
                logger.info('Copy %s to Documents folder', filename)
                shutil.copy2(src,
                             os.path.join(home, 'Documents', filename))
            else:
                logger.error(f'Error when getting file {doc['path']}')
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'documents', i)
        logger.info('Documents extraction complete')


def export_voice_memos(dry_run=False):
    """ Export user recordings as-is """
    global voice_memos
    if dry_run:
        voice_memos = accessor.list_files(path_like='Recordings/%.m4a')
        if pyotherside:
            pyotherside.send('analysis-complete', 'memos', len(voice_memos))
        logger.info('Found %d memos',len(voice_memos))
    else:
        i = 0
        for memo in voice_memos:
            src = accessor.get_file(memo['path'], memo['domain'])
            if src:
                filename = os.path.basename(memo['path'])
                logger.info('Copy %s as %s', src, filename)
                shutil.copy2(src,
                             os.path.join(home, 'Recordings', filename))
            else:
                logger.error(f'Error when getting file {memo['path']}')
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'memos', i)


def export_voicemail(dry_run=False):
    """ Export on-device voicemails, if any """
    global voicemail
    if dry_run:
        voicemail = reader.voicemail()
        logger.info('Found %d voicemails', len(voicemail['voicemails']))
        if pyotherside:
            pyotherside.send('analysis-complete', 'voicemail', len(voicemail['voicemails']))
    else:
        i = 0
        voicemail_extractor = VoicemailExtractor()
        for message in voicemail['voicemails']:
            voicemail_path = voicemail_extractor.get_audio_path(accessor, message['id'])
            if voicemail_path:
                logger.info('Copy %s', voicemail_path)
                shutil.copy2(voicemail_path,
                             os.path.join(home, 'Documents'))
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'voicemail', i)
        logger.info('Voicemail extraction complete')

# Map functions to keyword used in UI
functions = {
    'calls': migrate_call_history,
    'contacts': migrate_contacts,
    'podcasts': export_podcasts,  # OK
    'voicemail': export_voicemail,
    'documents': migrate_user_docs,
    'loyalty': export_loyalty,  # OK
    'messages': migrate_messages,
    'media': migrate_pictures_and_videos,
    'memos': export_voice_memos,  # OK
    'notes': export_notes,
    'events': export_calendar  # OK
}

def migrate(migrations, dry_run=False):
    """ Parent function to call specific migrations """
    if dry_run:
        for key, fun in functions.items():
            logger.info('Calling analysis function for %s', key)
            try:
                fun(dry_run)
            except Exception as e:
                logger.exception('Analysis function %s failed', key)
    else:
        # Only migrate what is in the migrations list
        # The actual order should mirror the UI
        for migration in migrations:
            try:
                functions[migration]()
            except Exception as e:
                logger.exception('Migration function %s failed', migration)
        logger.info('Migration complete')
        if pyotherside:
            pyotherside.send('migration-complete')


if __name__ == '__main__':
    backup_dir = sys.argv[1]
    open_backup(backup_dir)
    migrate([], True)
    migrate(['documents']) # 'documents', 'media'])

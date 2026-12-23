# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 Gwilherm Baudic <gbaudic@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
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
import copy
import shutil
import re
import logging
import json
import sys
import sqlite3
import time
import threading
import subprocess
import datetime as dt
from pathlib import Path
try:
    import pyotherside
except ImportError:
    pyotherside = None
sys.path.append(os.path.join(os.path.dirname(__file__), 'ios-backup-core', 'src'))
from ios_backup_core.backup import BackupReader, LocalBackupAccessor, open_local_backup
from ios_backup_core.extractors.photos import PhotoExtractor
from ios_backup_core.extractors.podcasts import podcasts_to_opml
from ios_backup_core.extractors.calendar_events import events_to_ics
from ios_backup_core.extractors.voicemail import VoicemailExtractor
from ios_backup_core.extractors.messages import MessageExtractor
from ios_backup_core.contacts import ContactResolver


reader = None
accessor = None
home = Path.home()
working_dir = os.path.join(home, 'Documents', 'appleseed')
notes = dict()
photos = dict()
events = dict()
calls = dict()
contacts = dict()
contacts2 = None
podcasts = dict()
loyalty_db = None
messages = dict()
voicemail = dict()
voice_memos = list()
docs = list()
history = dict()
backup_dir = ""

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

fh = logging.FileHandler(os.path.join(home, 'Documents', 'harbour-appleseed.log'), encoding='utf-8')
fh.setLevel(logging.DEBUG)
ch = logging.StreamHandler()
ch.setLevel(logging.DEBUG)

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

fh.setFormatter(formatter)
ch.setFormatter(formatter)

# add handlers to logger
logger.addHandler(fh)
logger.addHandler(ch)

os.makedirs(working_dir, exist_ok=True)


def open_backup(path, password=None):
    """Opens a backup for further processing"""
    global reader, accessor, backup_dir
    try:
        backup_dir = path
        accessor = open_local_backup(path, password)
        reader = BackupReader(accessor)
        logger.info('Successfully opened backup %s with%s password', path, '' if password else 'out')
        if pyotherside:
            pyotherside.send('opening-complete')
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
    """Export contents of Notes app into text files"""
    global notes
    if dry_run:
        notes = reader.notes()
        if pyotherside:
            pyotherside.send('analysis-complete', 'notes', len(notes['notes']))
        logger.info('Found %d notes', len(notes['notes']))
    else:
        i = 0
        pattern = re.compile(r'[\?\*\|\<\>:"\\/]')
        for note in notes['notes']:
            filename = note['note_id']
            if not note['title'] == 'Untitled':
                # Use note title as file name if one is given
                # Do a basic sanitization of it, based on Windows exclusion list
                # See https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file
                # This should only be needed for off-device testing, though
                filename = note['title']
                filename = re.sub(pattern,' ', filename)
            logger.info('Write note %d (%s) to file', i, filename)
            with open(os.path.join(working_dir, f'{filename}.txt'), 'w', encoding='utf-8') as f:
                f.write(note['body'])
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'notes', i)
        logger.info('All notes written')


def export_podcasts(dry_run=False):
    """Export podcast subscriptions as OPML file"""
    global podcasts
    if dry_run:
        podcasts = reader.podcasts()
        if pyotherside:
            pyotherside.send('analysis-complete', 'podcasts', len(podcasts['podcasts']))
        logger.info('Found %d podcasts', len(podcasts['podcasts']))
    else:
        opml = podcasts_to_opml(podcasts['podcasts'])
        with open(os.path.join(working_dir, 'podcasts.opml'), 'w', encoding='utf-8') as f:
            f.write(opml)
        logger.info('Wrote podcasts to podcasts.opml')
        if pyotherside:
            pyotherside.send('migration-progress', 'podcasts', len(podcasts['podcasts']))


def export_calendar(dry_run=False):
    """Export calendar events as ics file"""
    global events
    if dry_run:
        events = reader.calendar_events()
        if pyotherside:
            pyotherside.send('analysis-complete', 'events', len(events['events']))
        logger.info('Found %d events', len(events['events']))
    else:
        with open(os.path.join(working_dir, "events.ics"), mode="w", encoding="utf-8", newline="") as f:
            f.write(events_to_ics(events['events']))
        if pyotherside:
            pyotherside.send('migration-progress', 'events', len(events['events']))
        logger.info('Wrote %d events', len(events['events']))


def export_loyalty(dry_run=False):
    """Export loyalty cards data from Fira app"""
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

            with open(os.path.join(working_dir, 'sailcards.json'), 'w', encoding='utf-8') as outfile:
                json.dump(handles, outfile, indent=4)

            if pyotherside:
                pyotherside.send('migration-progress', 'loyalty', records)
            logger.info(f'Exported {records} loyalty records')
        else:
            logger.warning('No loyalty cards to export')


def migrate_call_history(dry_run=False):
    """Export and migrate call history"""
    global calls
    if dry_run:
        calls = reader.calls()
        if pyotherside:
            pyotherside.send('analysis-complete', 'calls', calls['total'])
        logger.info('Found %d calls', calls['total'])
    else:
        # read everything
        calls = reader.calls(offset=0, limit=calls['total'])
        temp_dict = dict()

        for call in calls['calls']:
            # Reshape output contents to match commhistory expectations
            number = call['address']
            if number not in temp_dict:
                call_thread = dict()
                call_thread['to'] = number
                call_thread['type'] = 'call'
                call_thread['events'] = list()
                temp_dict[number] = call_thread
            call_item = dict()
            call_item['direction'] = 'out' if call['direction'] == 'outgoing' else 'in'
            call_item['date'] = call['date']
            # Compute end date from duration and start date
            call_date = dt.datetime.fromisoformat(call['date'])
            delta = dt.timedelta(seconds=call['duration'])
            end_date = call_date + delta
            call_item['endDate'] = end_date.isoformat()
            if call['status'] == 'missed':
                call_item['missed'] = True
            temp_dict[number]['events'].append(call_item)

        calls_ch = list(temp_dict.values())
        # Write JSON
        with open(os.path.join(working_dir, 'calllogs.json'), mode='w', encoding='utf-8') as f:
            json.dump(calls_ch, f, indent=4)
        logger.info('Wrote %d calls to JSON file', len(calls_ch))
        logger.info('Call history export complete')


def import_call_history():
    """Import call history"""
    try:
        subprocess.run('commhistory-tool import-json ~/Documents/appleseed/calllogs.json', shell=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    except subprocess.CalledProcessError as e:
        logger.exception(e)
        if pyotherside:
            pyotherside.send('python-error', str(e))
    else:
        subprocess.run('pkill voicecall-ui', shell=True)
        logger.info('Call import complete')


def migrate_contacts(dry_run=False):
    """Export and migrate contacts through a VCF file"""
    global contacts, contacts2
    if dry_run:
        resolver = ContactResolver()
        contacts = resolver.list_contacts(accessor)
        contacts2 = resolver.load_contacts(accessor)
        if pyotherside:
            pyotherside.send('analysis-complete', 'contacts', len(contacts['contacts']))
        logger.info('Found %d contacts', len(contacts['contacts']))
    else:
        pass
    pass


def migrate_messages(dry_run=False):
    """Extract all messages (SMS, MMS/RCS with attachments)"""
    global messages
    if dry_run:
        messages = reader.messages()
        msg_count = sum([c['message_count'] for c in messages['conversations']])
        if pyotherside:
            pyotherside.send('analysis-complete', 'messages', msg_count)
        logger.info('Found %d messages', msg_count)
    else:
        extractor = MessageExtractor()
        json_messages = list()
        json_mms_messages = list()
        attachments_path = os.path.join(home, 'Documents', 'appleseed', 'mmsfiles')
        os.makedirs(attachments_path, exist_ok=True)

        for conversation in messages['conversations']:
            chat = dict()
            chat['handle_id'] = conversation['chat_id']
            chat['type'] = 'sms'
            chat['messages'] = list()
            chat['to'] = conversation['display_name']
            #TODO phone number!
            mms_chat = copy.deepcopy(chat)
            messages = extractor.get_messages(accessor, conversation['chat_id'], contacts2,
                                              limit=conversation['message_count'])
            for message in messages['messages']:
                msg = dict()
                msg['date'] = message['date']
                msg['direction'] = 'out' if message['is_from_me'] else 'in'
                msg['text'] = message['text']
                if message['has_attachments']:
                    # MMS or iMessage, that comm_history does not support in json: set it aside
                    attachments_filtered = list()
                    for attachment in message['attachments']:
                        # Normalize path
                        file_path = attachment['filename']
                        file_path = file_path[file_path.find('Library'):]
                        source_path = accessor.get_file(file_path, 'MediaDomain')

                        if source_path:
                            logger.info('Copy %s to %s', source_path, attachments_path)
                            shutil.copy2(source_path, os.path.join(attachments_path, attachment['transfer_name']))
                            attachments_filtered.append(attachment)
                        else:
                            logger.error('%s not found in backup. Skipping', file_path)
                    msg['attachments'] = attachments_filtered
                    mms_chat['messages'].append(msg)
                else:
                    chat['messages'].append(msg)
            if chat['messages']:
                json_messages.append(chat)
            if mms_chat['messages']:
                json_mms_messages.append(mms_chat)

        # Write JSON
        with open(os.path.join(working_dir, 'messages.json'), mode='w', encoding='utf-8') as f:
            json.dump(json_messages, f, indent=4)
        with open(os.path.join(working_dir, 'mms.json'), mode='w', encoding='utf-8') as f:
            json.dump(json_mms_messages, f, indent=4)
        msg_count = sum([c['message_count'] for c in messages['conversations']])
        if pyotherside:
            pyotherside.send('migration-progress', 'messages', msg_count)
        logger.info('Message extraction as JSON complete')


def import_messages():
    """Import messages through commhistory-tool """
    try:
        subprocess.run('commhistory-tool import-json ~/Documents/appleseed/messages.json', shell=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    except subprocess.CalledProcessError as e:
        logger.exception(e)
        if pyotherside:
            pyotherside.send('python-error', str(e))
    else:
        subprocess.run('pkill jolla-messages', shell=True)
        logger.info('Messages import complete')


def migrate_pictures_and_videos(dry_run=False):
    """Extract media from backup and put it at its place"""
    global photos
    media_extractor = PhotoExtractor()
    if dry_run:
        photos = media_extractor.list_photos(accessor)
        if pyotherside:
            pyotherside.send('analysis-complete', 'media', photos['total'])
        logger.info('Found %d media files', photos['total'])
    else:
        i = 0
        photos = media_extractor.list_photos(accessor, limit=photos['total'])
        for media in photos['photos']:
            source_path = accessor.get_file(media['relative_path'], 'CameraRollDomain')

            if source_path:
                destination_path = os.path.join(home,
                    'Videos' if media['kind'] == 'video' else 'Pictures',
                    'Camera',
                    media['filename']
                )

                logger.info('Copy %s to %s', source_path, destination_path)
                shutil.copy2(source_path, destination_path)
            else:
                logger.error('%s not found in backup. Skipping', media['relative_path'])
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'media', i)
        logger.info('Media migration complete')


def migrate_user_docs(dry_run=False):
    """Migrate user documents"""
    global docs
    if dry_run:
        docs = accessor.list_files(path_like='File Provider Storage/%')
        extra_docs = accessor.list_files(path_like='Documents/%')
        for doc in extra_docs:
            if '.Trash' not in doc['path'] and doc['domain'] in ['AppDomain-com.apple.Numbers',
                                                                 'AppDomain-com.apple.Pages',
                                                                 'AppDomain-com.apple.Keynote',
                                                                 'AppDomain-com.apple.iMovie',
                                                                 'AppDomain-com.apple.GarageBand',
                                                                 'AppDomain-com.foxitcorporation.reader',
                                                                 'AppDomain-org.mozilla.ios.Firefox']:
                docs.append(doc)

        if pyotherside:
            pyotherside.send('analysis-complete', 'documents', len(docs))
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
                logger.error('Error when getting file %s', doc['path'])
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
        logger.info('Found %d memos', len(voice_memos))
    else:
        i = 0
        recordings_path = os.path.join(home, 'Documents', 'Recordings')
        if voice_memos:
            os.makedirs(recordings_path, exist_ok=True)
        for memo in voice_memos:
            src = accessor.get_file(memo['path'], memo['domain'])
            if src:
                filename = os.path.basename(memo['path'])
                logger.info('Copy %s as %s', src, filename)
                shutil.copy2(src, recordings_path)
            else:
                logger.error('Error when getting file %s', memo['path'])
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
                shutil.copy2(voicemail_path, working_dir)
            i += 1
            if pyotherside:
                pyotherside.send('migration-progress', 'voicemail', i)
        logger.info('Voicemail extraction complete')


def export_browser_history(dry_run=False):
    """ Export history """
    global history
    if dry_run:
        history = reader.browser_history()
        logger.info('Found %d history records', history['total'])
        if pyotherside:
            pyotherside.send('analysis-complete', 'history', history['total'])
    else:
        # Write JSON
        with open(os.path.join(working_dir, 'browser_history.json'), mode='w', encoding='utf-8') as f:
            json.dump(history['visits'], f, indent=4)
        if pyotherside:
            pyotherside.send('migration-progress', 'history', history['total'])
        logger.info('History extraction complete')


# Map functions to keyword used in UI
functions = {
    'calls': migrate_call_history,
    'contacts': migrate_contacts,
    'podcasts': export_podcasts,  # OK
    'voicemail': export_voicemail,
    'documents': migrate_user_docs,
    'loyalty': export_loyalty,  # OK
    'messages': migrate_messages,
    'media': migrate_pictures_and_videos,  # OK
    'memos': export_voice_memos,  # OK
    'notes': export_notes,  # OK
    'events': export_calendar,  # OK
    'history': export_browser_history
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
                if pyotherside:
                    pyotherside.send('python-error', str(e))
        if pyotherside:
            pyotherside.send('migration-ready')
    else:
        # Only migrate what is in the migrations list
        # The actual order should mirror the UI
        logger.info('Requested migrations: %s', migrations)
        for migration in migrations:
            try:
                functions[migration]()
            except Exception as e:
                logger.exception('Migration function %s failed', migration)
                if pyotherside:
                    pyotherside.send('python-error', str(e))
        logger.info('Migration complete')
        if pyotherside:
            pyotherside.send('migration-complete')


class Runner:
    def __init__(self):
        # Set bgthread to a finished thread so we never
        # have to check if it is None.
        self.bgthread = threading.Thread()
        self.bgthread.start()

    def run(self, migrations, dry_run=False):
        if self.bgthread.is_alive():
            return
        self.bgthread = threading.Thread(target=migrate, args=(migrations, dry_run))
        self.bgthread.start()

runner = Runner()


#if __name__ == '__main__':
#    backup_dir = sys.argv[1]
#    open_backup(backup_dir)
#    migrate([], True)
#    migrate(['documents']) # 'documents', 'media'])

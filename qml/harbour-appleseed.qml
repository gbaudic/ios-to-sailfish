// SPDX-FileCopyrightText: 2026 Gwilherm Baudic <gbaudic@users.noreply.github.com>
// SPDX-License-Identifier: GPL-3.0-or-later
/* 
 * ios-to-sailfish - A collection of Python scripts to easily migrate from iOS to SailfishOS
 * Copyright (c) 2026 G. Baudic
 *
 * ios-to-sailfish is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation; either version 3 of the License, or
 * (at your option) any later version.
 *
 * ios-to-sailfish is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

import QtQuick 2.0
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.5
import "pages"

ApplicationWindow {
    initialPage: Component { FirstPage { } }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")
    allowedOrientations: defaultAllowedOrientations

    Python {
        id: python

        property string backup_version: '1.0'
        property string ui_version: '0.1'
        property string backupDirectory

        signal encryptedBackup()
        signal notABackup()
        signal decryptionError()
        signal analysisComplete(string type, int count)
        signal migrationReady()
        signal migrationProgress(string type, int index)
        signal migrationComplete()
        signal openingComplete()
        signal pythonError(string message)

        Component.onCompleted: {
            setHandler('encrypted-backup', encryptedBackup)
            setHandler('not-a-backup', notABackup)
            setHandler('decryption-error', decryptionError)
            setHandler('analysis-complete', analysisComplete)
            setHandler('migration-ready', python.migrationReady)
            setHandler('migration-progress', migrationProgress)
            setHandler('migration-complete', migrationComplete)
            setHandler('opening-complete', openingComplete)
            setHandler('python-error', pythonError)

            addImportPath(Qt.resolvedUrl('..'));

            importModule('bridge', function () {});
        }

        function migrate(types) {
            call('bridge.runner.run', [types])
        }
        
        onOpeningComplete: {
            call('bridge.runner.run', [[], true])
        }

        function forwardPassword(password) {
            // Reattempt to open backup using user-supplied password
            call('bridge.open_backup', [backupDirectory, password])
        }

        function forwardDirectory(directory) {
            backupDirectory = directory
            call('bridge.open_backup', [directory])
        }

        onError: {
            console.error('Python failure: ', traceback);
        }

        onReceived: {
            console.log('unhandled message: ' + data);
        }
    }
}

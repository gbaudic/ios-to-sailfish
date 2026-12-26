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
import Sailfish.Pickers 1.0

Page {
    id: page

    // The effective value will be restricted by ApplicationWindow.allowedOrientations
    allowedOrientations: Orientation.All

    property string directoryPath: ""
    property bool isEncrypted: false
    property bool changeToSelection: false
    property var counts: {  }
    
    Connections {
        target: python
        onEncryptedBackup: {
            isEncrypted = true
            pageStack.push(Qt.resolvedUrl("PasswordDialog.qml"))
        }
        onNotABackup: {
            Notices.show(qsTr("The selected folder %1 is not a valid backup").arg(directoryPath))
        }
        onDecryptionError: {
            Notices.show(qsTr("Error while decrypting backup"))
        }
        onMigrationReady: {
            // Delay page transition to give the folder selection dialog sufficient time to disappear
            changeToSelection = true
        }
        onAnalysisComplete: {
            counts[type] = count
        }
    }
    
    Connections {
        target: pageStack
        
        onBusyChanged: {
            if (!pageStack.busy && changeToSelection) {
                // Prevent duplicate moves
                changeToSelection = false
                pageStack.pushAttached(selectionPage, { isEncrypted: isEncrypted, counts: counts })
            }
        }
    }
    
    SelectionPage {
        id: selectionPage
    }

    // To enable PullDownMenu, place our content in a SilicaFlickable
    SilicaFlickable {
        anchors.fill: parent

        // PullDownMenu and PushUpMenu must be declared in SilicaFlickable, SilicaListView or SilicaGridView
        PullDownMenu {
            MenuItem {
                text: qsTr("About")
                onClicked: pageStack.push(Qt.resolvedUrl("AboutPage.qml"))
            }
            MenuItem {
                text: qsTr("Select backup folder")
                onClicked: pageStack.push(backupFolderPickerPage)
            }
        }

        // Tell SilicaFlickable the height of its content.
        contentHeight: column.height

        // Place our content in a Column.  The PageHeader is always placed at the top
        // of the page, followed by our content.
        Column {
            id: column

            width: page.width
            height: page.height
            spacing: Theme.paddingLarge
            PageHeader {
                title: qsTr("Appleseed")
            }
            Label {
                id: instruction
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin
                horizontalCenter: parent.horizontalCenter
                verticalCenter: parent.verticalCenter
                wrapMode: Text.WordWrap
                verticalAlignment: "AlignVCenter"
                horizontalAlignment: "AlignHCenter"
                text: qsTr("Please select the folder containing backup data")
                visible: directoryPath === ""
                font.pixelSize: Theme.fontSizeLarge
            }
            Label {
                id: selectedPath
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin
                wrapMode: Text.WordWrap
                horizontalAlignment: "AlignHCenter"
                text: qsTr("Selected directory: %1").arg(directoryPath)
                visible: directoryPath !== ""
                font.pixelSize: Theme.fontSizeLarge
            }
        }
    }
    
    Component {
        id: backupFolderPickerPage
        FolderPickerPage {
            dialogTitle: qsTr("Select backup folder")
            showSystemFiles: true
            onSelectedPathChanged: {
                page.directoryPath = selectedPath
                python.forwardDirectory(page.directoryPath)
            }
        }
    }

}

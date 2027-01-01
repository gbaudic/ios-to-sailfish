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

Page {
    id: aboutPage
    allowedOrientations: Orientation.All

    SilicaFlickable {
        id: flickable
        anchors.fill: parent

        VerticalScrollDecorator { flickable: flickable }

        contentWidth: aboutColumn.width
        contentHeight: aboutColumn.height + aboutColumn.spacing

        Column {
            id: aboutColumn

            width: aboutPage.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: qsTr("About Appleseed")
            }

            Column {
                spacing: Theme.paddingLarge

                anchors {
                    left: parent.left
                    right: parent.right
                    margins: Theme.paddingLarge
                    horizontalCenter: parent.horizontalCenter
                }
                
                Image {
                    id: logo
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Theme.itemSizeExtraLarge
                    height: Theme.itemSizeExtraLarge
                    fillMode: Image.PreserveAspectFit
                    source: "/usr/share/icons/hicolor/172x172/apps/harbour-appleseed.png"
                }

                Column {
                    Label {
                        text: qsTr('Appleseed %1').arg(python.ui_version)
                        color: Theme.highlightColor
                    }

                    Label {
                        text: 'https://github.com/gbaudic/ios-to-sailfish'
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryColor
                    }
                }

                Label {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: [
                        '© 2026 '+ qsTr("Gwilherm Baudic and contributors"),
                        qsTr("License: GPLv3 or later"),
                        '<a href="https://github.com/gbaudic/ios-to-sailfish">' + qsTr("Website") + '</a>',
                        '',
                        'ios-backup-core ' + python.backup_version,
                        'PyOtherSide ' + python.pluginVersion(),
                        'Python ' + python.pythonVersion()
                    ].join('\n')
                }
            }
        }
    }
}
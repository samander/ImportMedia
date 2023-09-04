#-------------------------------------------------
#
# Project created by QtCreator 2013-12-29T20:49:35
#
#-------------------------------------------------


# Copies the given files to the destination directory
defineTest(copyToDestdir) {
    files = $$1

    for(FILE, files) {
        DDIR = $$DESTDIR

        # Replace slashes in paths with backslashes for Windows
        win32:FILE ~= s,/,\\,g
        win32:DDIR ~= s,/,\\,g

        QMAKE_POST_LINK += $$QMAKE_COPY $$quote($$FILE) $$quote($$DDIR) $$escape_expand(\\n\\t)
    }

    export(QMAKE_POST_LINK)
}

QT       += core gui xml

greaterThan(QT_MAJOR_VERSION, 4): QT += widgets

TARGET = Import_Media
TEMPLATE = app

RC_ICONS = import_media.ico

SOURCES += main.cpp\
        importmediawindow.cpp

HEADERS  += importmediawindow.h

FORMS    += importmediawindow.ui

OTHER_FILES += \
    $$_PRO_FILE_PWD_\import_media_config.xml


copyToDestdir($$OTHER_FILES)

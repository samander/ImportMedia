#include "importmediawindow.h"
#include <QApplication>

int main(int argc, char *argv[])
{
    QApplication a(argc, argv);
    ImportMediaWindow w;
    w.load_config();
    w.show();
    return a.exec();
}

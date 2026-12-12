#include <cstring>
#include <QApplication>
#include <QLabel>
#include <QString>
#include <QTimer>
#include "device_template/core.h"

int main(int argc, char **argv)
{
    const bool smoke = argc == 2 && std::strcmp(argv[1], "--smoke") == 0;
    QApplication app(argc, argv);
    QLabel label(QString::fromLatin1(device_template_profile()));
    label.show();
    if (smoke) {
        QTimer::singleShot(0, &app, SLOT(quit()));
    }
    return app.exec();
}

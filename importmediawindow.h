#ifndef IMPORTMEDIAWINDOW_H
#define IMPORTMEDIAWINDOW_H

#include "qtreewidget.h"
#include <QMainWindow>
#include <QRegularExpression>
#include <QFileInfo>
#include <QDir>
#include <QProcess>
#include <QQueue>
#include <QComboBox>
#include <QThread>

#include <QMessageBox>
namespace Ui {
class ImportMediaWindow;
}

class ImportMediaWindow : public QMainWindow
{
    Q_OBJECT
    QThread workerThread;
    QThread listerThread;
    QMap<QString, QPixmap> previewCache;
public:
    explicit ImportMediaWindow(QWidget *parent = 0);
    ~ImportMediaWindow();
    void load_config();
    enum class RequestTypes
      {
         CopyFile,
         MoveFile,
         ListFiles,
      };

public slots:
    void updateProgress(uint64_t update);
    void processFile(const QFileInfo &item,
                    const QFileInfo &dest,
                    bool renamed,
                    ImportMediaWindow::RequestTypes requestType);

private slots:
    void on_source_browse_button_clicked();
    void on_destination_browse_button_clicked();
    void on_run_button_clicked();
    int file_count(QStringList, QString, int&);
    void write_config();
    void update_combo_box(QQueue<QString>*, QComboBox*, QString*);
    void on_configApplyButton_clicked();
    void build_file_list(QString);
    void on_pushButton_clicked();
    void process();
    void on_import_op_combo_box_currentIndexChanged(int index);
    void on_source_directory_combo_box_activated(int index);
    void on_destination_directory_combo_box_activated(int index);
    void on_import_op_combo_box_activated(int index);
    void onTreeWidgetDoubleClicked(QTreeWidgetItem *item, int column);
signals:
    void sendJob(const QString &,
                 const QString &,
                 ImportMediaWindow::RequestTypes requestType,
                 uint64_t size);

signals:
    void sendListJob(const QFileInfo &item,
                     const QString &destinationPath,
                     QStringList filters,
                     bool renamed_allowed,
                     ImportMediaWindow::RequestTypes requestType);

private:
    Ui::ImportMediaWindow *ui;
    QRegularExpression image_files;
    QRegularExpression movie_files;
    QStringList image_filters;
    QStringList movie_filters;
    QQueue<QString> dest_directory_queue;
    QQueue<QString> source_directory_queue;
    QString config_xml;
    int fileCount;
    int64_t aggragateFileSize;
    int count_processed;
    ImportMediaWindow::RequestTypes op_type;
};

class WorkerThread : public QThread
{
    Q_OBJECT
public:
    explicit WorkerThread(){
        fileCount=0;
    }
signals:
    void updateProgress(int);
public slots:
    void doWork(const QString &parameter1,
                const QString &parameter2,
                ImportMediaWindow::RequestTypes requestType,
                uint64_t size) {
        if(size >= 0x100000){
            size = (size >> 6);
        }else if(size <= 0x100000){
            size = 1;
        }
        fileCount++;
        if(requestType == ImportMediaWindow::RequestTypes::CopyFile){
            QFile file_copy(parameter1);
            file_copy.copy(parameter1, parameter2);
        }
        else if(requestType == ImportMediaWindow::RequestTypes::MoveFile){
            rename(parameter1.toStdString().c_str(), parameter2.toStdString().c_str());
        }
        emit updateProgress(size);
    }
private:
    int fileCount;
};


class WorkerListThread : public QThread
{
    Q_OBJECT
public:
    explicit WorkerListThread(){
        fileCount=0;
    }
signals:
    void processFile(const QFileInfo,
                     const QFileInfo,
                     bool renamed,
                     ImportMediaWindow::RequestTypes requestType);
    void updateProgress(int);
public slots:

    int test_rename(QDir dest_directory, QStringList filters, QString test_name)
    {
        int rc = 0;
        QStringList dest_file_list = dest_directory.entryList(filters, QDir::Files, QDir::NoSort);
        QStringList::const_iterator dest_iter = dest_file_list.begin();
        QStringList::const_iterator dest_end = dest_file_list.end();
        while(dest_iter != dest_end){
            if((*dest_iter) == test_name){
                rc = 1;
                break;
            }
            dest_iter++;
        }
        return rc;
    }


    void doWork(const QFileInfo &item,
                const QString &destinationPath,
                QStringList filters,
                bool renamed_allowed,
                ImportMediaWindow::RequestTypes requestType) {
        fileCount++;
        bool renamed = false;
        bool success = true;
        bool process_entry = true;

        QFileInfo dest_file;
        const QDateTime ti = item.lastModified().toTimeSpec(Qt::LocalTime);
        QStringList time_components = ti.toString(Qt::ISODate).split("-");
        QString year = time_components[0];
        QString month = time_components[1];
        QDir dest_directory;
        QString destination_path = destinationPath;
        destination_path.append("/" + year + "/" + month + "/");
        dest_directory.mkpath(destination_path);
        dest_directory.setPath(destination_path);
        if(dest_directory.exists() == false){
            QMessageBox msgBox;
            msgBox.setText("Could not create destination directory!!");
            msgBox.exec();
            success = false;
        }
        dest_file.setFile(dest_directory,item.completeBaseName() + "." +item.completeSuffix());
        if(dest_file.exists() == true){
            renamed = true;
            if (renamed_allowed) {
                // rename file to something that isn't already in the destination directory
                int index = 0;
                int retries = 10;
                QString new_base_name;
                do{
                    QString index_string;
                    index_string.setNum(index++);
                    new_base_name = dest_file.completeBaseName() + "-" + index_string + "." +item.completeSuffix();
                }while(test_rename(dest_directory, filters, new_base_name) && retries--);
                if(retries == 0){
                    QMessageBox msgBox;
                    msgBox.setText("Could not find a suitable file name replacment for move!!");
                    msgBox.exec();
                    success = false;
                }
                dest_file.setFile(dest_directory, new_base_name);
            }
        }
        process_entry = (success == true && ((renamed == false) || (renamed_allowed == true)));
        if(process_entry) {
            emit processFile(item, dest_file, renamed, requestType);
        }else{
            uint64_t size = item.size();
            if(size >= 0x100000){
                size = (size >> 6);
            }else if(size <= 0x100000){
                size = 1;
            }
            emit updateProgress(size);
        }
    }
private:
    int fileCount;
};


#endif // IMPORTMEDIAWINDOW_H

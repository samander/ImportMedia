#include "importmediawindow.h"
#include "ui_importmediawindow.h"
#include <QFileDialog>
#include <QPlainTextEdit>
#include <QTreeWidgetItem>
#include <QTreeWidget>
#include <QStringList>
#include <QMessageBox>
#include <iostream>
#include <QRegularExpression>
#include <QDateTime>
#include <QDir>
#include <QProcess>
#include <QFile>
#include <QXmlStreamReader>
#include <QXmlStreamWriter>
#include <QXmlStreamAttributes>
#include <QTextStream>
#include <QMdiSubWindow>
#include <QThread>
#include <QFileInfo>
#include <QDesktopServices>
#include <QUrl>

using namespace std;

void ImportMediaWindow::updateProgress(uint64_t update){
    fileCount++;
    int progress = ui->import_progress_bar->value();
    ui->import_progress_bar->setValue(progress + update);
    ui->lcdNumber->display(fileCount);
}

void ImportMediaWindow::processFile(const QFileInfo &item,
                                    const QFileInfo &dest,
                                    bool renamed,
                                    ImportMediaWindow::RequestTypes requestType){
    QList<QTreeWidgetItem *> items;
    ui->source_file_text_box->insertPlainText(item.absoluteFilePath() + "\n");
    QTreeWidgetItem *wentry = new QTreeWidgetItem(ui->treeWidget);
    // Add preview for images only
    if (image_files.match(item.suffix()).hasMatch()) {
        QPixmap pixmap(item.absoluteFilePath());
        if (!pixmap.isNull()) {
            QPixmap scaled = pixmap.scaled(120, 90, Qt::KeepAspectRatio, Qt::SmoothTransformation);
            previewCache[item.absoluteFilePath()] = scaled;
            wentry->setData(0, Qt::DecorationRole, scaled);
        }
    }
    wentry->setText(0, item.fileName());
    wentry->setText(1, item.suffix());
    wentry->setText(2, item.lastModified().toString(Qt::ISODate));
    QString report_size;
    uint64_t size = item.size();
    float bigNum = size;
    if(size > 1073741824){
        bigNum /= 1073741824;
        report_size.setNum(bigNum,'g',3);
        report_size += "GB";
    }else if(size > 1048576){
        bigNum /= 1048576;
        report_size.setNum(bigNum,'g',3);
        report_size += "MB";
    }else if(size < 1024){
        report_size = "1k";
    }else{
        size /= 1024;
        report_size.setNum(size);
        report_size += "k";
    }
    wentry->setText(3, report_size);

    if(renamed == true){
        wentry->setText(4, "yes");
    }else{
        wentry->setText(4, "no");
    }
    items.append(wentry);

    ui->dest_file_text_box->insertPlainText(dest.absoluteFilePath() + "\n");
    emit sendJob(item.absoluteFilePath(), dest.absoluteFilePath(), requestType, item.size());
    ui->treeWidget->insertTopLevelItems(0, items);
    count_processed++;
}

void ImportMediaWindow::onTreeWidgetDoubleClicked(QTreeWidgetItem *item, int column)
{
    // existing code unchanged
    int row = ui->treeWidget->indexOfTopLevelItem(item);
    QStringList sourceLines = ui->source_file_text_box->toPlainText().split('\n', Qt::SkipEmptyParts);
    if (row < sourceLines.size()) {
        QString filePath = sourceLines.at(row);
        if (image_files.match(QFileInfo(filePath).suffix()).hasMatch()) {
            QDesktopServices::openUrl(QUrl::fromLocalFile(filePath));
        }
    }
}

ImportMediaWindow::ImportMediaWindow(QWidget *parent) :
    QMainWindow(parent),
    ui(new Ui::ImportMediaWindow)
{
    fileCount = 0;
    ui->setupUi(this);
    connect(ui->treeWidget, &QTreeWidget::itemDoubleClicked,
            this, &ImportMediaWindow::onTreeWidgetDoubleClicked);
    op_type = ImportMediaWindow::RequestTypes::ListFiles;
    ui->source_file_text_box->setLineWrapMode(QPlainTextEdit::NoWrap);
    ui->destination_directory_combo_box->setInsertPolicy(QComboBox::InsertAtTop);
    ui->destination_directory_combo_box->setEditable(true);
    ui->destination_directory_combo_box->setMaxCount(10);
    ui->destination_directory_combo_box->setSizeAdjustPolicy(QComboBox::AdjustToContents);
    ui->destination_directory_combo_box->setDuplicatesEnabled(false);

    ui->source_directory_combo_box->setInsertPolicy(QComboBox::InsertAtTop);
    ui->source_directory_combo_box->setEditable(true);
    ui->source_directory_combo_box->setMaxCount(10);
    ui->source_directory_combo_box->setSizeAdjustPolicy(QComboBox::AdjustToContents);
    ui->source_directory_combo_box->setDuplicatesEnabled(false);

    image_files.setPatternOptions(QRegularExpression::CaseInsensitiveOption);
    image_files.setPattern("\\b(bmp|dds|gif|jpg|jpeg|png|psd|pspimage|tga|thm|tif|tiff|yuv)\\b");
    movie_files.setPatternOptions(QRegularExpression::CaseInsensitiveOption);
    movie_files.setPattern("\\b(3g2|3gp|asf|asx|avi|flv|m4v|mov|mp4|mpg|rm|srt|swf|vob|wmv|mts)\\b");

    movie_filters << "*.3g2" << "*.3gp" << "*.asf" << "*.asx" << "*.avi" << "*.flv";
    movie_filters << "*.m4v" << "*.mov" << "*.mp4" << "*.mpg" << "*.rm" << "*.srt" << "*.swf" << "*.vob" << "*.wmv" << "*.mts";
    image_filters << "*.bmp" << "*.dds" << "*.gif" << "*.jpg" << "*.jpeg" << "*.png";
    image_filters << "*.psd" << "*.pspimage" << "*.tga" << "*.thm" << "*.tif" << "*.tiff" << "*.yuv";

    WorkerThread *worker = new WorkerThread;
    worker->start();
    worker->moveToThread(&workerThread);
    connect(&workerThread, &QThread::finished, worker, &QObject::deleteLater);
    connect(this, &ImportMediaWindow::sendJob, worker, &WorkerThread::doWork);
    connect(worker, &WorkerThread::updateProgress, this, &ImportMediaWindow::updateProgress);
    workerThread.start();

    WorkerListThread *workerList = new WorkerListThread;
    workerList->start();
    workerList->moveToThread(&listerThread);
    connect(&listerThread, &QThread::finished, workerList, &QObject::deleteLater);
    connect(this, &ImportMediaWindow::sendListJob, workerList, &WorkerListThread::doWork);
    connect(workerList, &WorkerListThread::processFile, this, &ImportMediaWindow::processFile);
    connect(workerList, &WorkerListThread::updateProgress, this, &ImportMediaWindow::updateProgress);
    listerThread.start();

}

ImportMediaWindow::~ImportMediaWindow()
{
    workerThread.quit();
    workerThread.wait();
    listerThread.quit();
    listerThread.wait();
    delete ui;
}

void ImportMediaWindow::on_source_browse_button_clicked()
{
    ui->lcdNumber->display(0);
    ui->lcdNumber_2->display(0);
    ui->source_file_text_box->clear();
    ui->dest_file_text_box->clear();
    ui->treeWidget->clear();
    ui->import_progress_bar->setValue(0);
    QString sourceDirectoryName = QFileDialog::getExistingDirectory(this, tr("Source Directory"), "This PC" , (QFileDialog::ShowDirsOnly | QFileDialog::DontResolveSymlinks));
    if (!sourceDirectoryName.isEmpty()) {
       update_combo_box(&source_directory_queue, ui->source_directory_combo_box, &sourceDirectoryName);
    }
}

void ImportMediaWindow::on_destination_browse_button_clicked()
{
    ui->import_progress_bar->setValue(0);
    QString destinationDirectoryName = QFileDialog::getExistingDirectory(this, tr("Destination Directory"), "This PC", (QFileDialog::ShowDirsOnly | QFileDialog::DontResolveSymlinks));
    if (!destinationDirectoryName.isEmpty()) {
        update_combo_box(&dest_directory_queue, ui->destination_directory_combo_box, &destinationDirectoryName);
    }
}

void ImportMediaWindow::update_combo_box(QQueue<QString> *queue, QComboBox *combo_box, QString *directory)
{
    int queue_size = queue->size();
    if(queue_size >= 4){
        queue->dequeue();
    }
    if(directory){
        queue->enqueue(*directory);
    }
    combo_box->clear();
    QQueue<QString>::iterator begin = queue->begin();
    QQueue<QString>::iterator iter = queue->end();
    while(iter != begin){
        --iter;
        combo_box->addItem((*iter));
    }
    if(directory){
        combo_box->setEditText(*directory);
    }
}


void ImportMediaWindow::process()
{
    QStringList filters;
    filters.append(movie_filters);
    filters.append(image_filters);
    int numFiles = 0;
    fileCount = 0;
    ui->treeWidget->clear();

    ui->import_progress_bar->setMinimum(0);
    ui->import_progress_bar->setValue(0);
    ui->source_file_text_box->clear();
    ui->dest_file_text_box->clear();
    aggragateFileSize = file_count(filters, ui->source_directory_combo_box->currentText(), numFiles);
    ui->lcdNumber_2->display(numFiles);

    if(numFiles > 0){
        ui->import_progress_bar->setMaximum(aggragateFileSize);
        build_file_list(ui->source_directory_combo_box->currentText());
        if(op_type == ImportMediaWindow::RequestTypes::ListFiles){
            ui->lcdNumber->display(count_processed);
            //ui->import_progress_bar->setMaximum(1);
            //ui->import_progress_bar->setValue(1);
        }
    }else{
        ui->import_progress_bar->setMaximum(1);
        ui->import_progress_bar->setValue(1);
    }
}

void ImportMediaWindow::on_run_button_clicked()
{
    ui->treeWidget->clear();
    ui->import_progress_bar->setMaximum(aggragateFileSize);
    ui->import_progress_bar->setValue(0);
    process();
}

void ImportMediaWindow::build_file_list(QString directory_path)
{
    QDir source_directory(directory_path);
    QList<QTreeWidgetItem *> items;
    QStringList filters;
    bool includeRenamedFiles = (ui->processRenamedFilescheckBox->checkState() == Qt::CheckState::Checked);
    filters.append(movie_filters);
    filters.append(image_filters);

    
    if(source_directory.exists() == false) {
        QMessageBox msgBox;
        msgBox.setText("Source directory does not exist!!");
        msgBox.exec();
    }else{
        const QFileInfoList source_file_list = source_directory.entryInfoList(filters, (QDir::AllDirs | QDir::NoDotAndDotDot | QDir::Files | QDir::Readable), QDir::DirsLast);
        QFileInfoList::const_iterator iter = source_file_list.begin();
        QFileInfoList::const_iterator end = source_file_list.end();
        while(iter != end){
            QString destination_path = ui->destination_directory_combo_box->currentText();
            if(destination_path.endsWith("/") == false){
                destination_path.append("/");
            }
            if((*iter).isDir() == false){
                if(destination_path.isEmpty() == false || op_type == ImportMediaWindow::RequestTypes::ListFiles){
                    QRegularExpressionMatch image_match = image_files.match((*iter).suffix());
                    QRegularExpressionMatch movie_match = movie_files.match((*iter).suffix());
                    if(image_match.hasMatch() == true){
                        destination_path.append(ui->photosSubdirectoryLineEdit->text());
                    }else if(movie_match.hasMatch() == true){
                        destination_path.append(ui->moviesSubdirectoryLineEdit->text());
                    }
                    emit sendListJob((*iter),
                                     destination_path,
                                     filters,
                                     includeRenamedFiles,
                                     op_type);
                }
            } else {
                build_file_list((*iter).absoluteFilePath());
            }
            iter++;
        }
    }
}

int ImportMediaWindow::file_count(QStringList filters, QString directory_path, int &numFiles)
{
    int size = 0;
    QDir dup_directory(directory_path);
    QFileInfoList dup_file_list = dup_directory.entryInfoList(filters, (QDir::AllDirs | QDir::NoDotAndDotDot | QDir::Files | QDir::Readable), QDir::NoSort);
    QFileInfoList::iterator iter = dup_file_list.begin();
    QFileInfoList::iterator end = dup_file_list.end();
    while(iter != end){
        if((*iter).isDir() == true){
            size += file_count(filters, (*iter).absoluteFilePath(), numFiles);
        }else{
            numFiles++;
            if((*iter).size() >= 0x100000){
                size += ((*iter).size() >> 6);
            }else if((*iter).size() <= 0x100000){
                size += 1;
            }
        }
        iter++;
    }
    return size;
}

void ImportMediaWindow::load_config()
{
    QString config_file = QCoreApplication::applicationDirPath() + "/import_media_config.xml";
    QFile input_xml(config_file);
    if (!input_xml.open(QIODevice::ReadOnly | QIODevice::Text)){
        QMessageBox msgBox;
        msgBox.setText("import_media_config.xml could not be read!! " + config_file);
        msgBox.exec();
        return;
    }

    QXmlStreamReader xml(&input_xml);

    while (!xml.atEnd() && !xml.hasError()) {
        QXmlStreamReader::TokenType token = xml.readNext();
        if(token == QXmlStreamReader::StartDocument) {
            continue;
        }
        if(token == QXmlStreamReader::StartElement){
            QStringView name = xml.name();
            QXmlStreamAttributes attributes = xml.attributes();
            QString directory(attributes.value("name").toString());
            if(name.compare(QString("dest_directory")) == 0){
                if(attributes.hasAttribute("name")){
                    dest_directory_queue.enqueue(directory);
                }
            }else if(name.compare(QString("source_directory")) == 0){
                if(attributes.hasAttribute("name")){
                    source_directory_queue.enqueue(directory);
                }
            }else if(name.compare(QString("subdirectory_structure")) == 0){
                if(attributes.hasAttribute("photos")){
                    ui->photosSubdirectoryLineEdit->setText(attributes.value("photos").toString());
                }
                if(attributes.hasAttribute("movies")){
                    ui->moviesSubdirectoryLineEdit->setText(attributes.value("movies").toString());
                }
            }else if(name.compare(QString("process_renamed_files")) == 0){
                if(attributes.hasAttribute("value")){
                    if(attributes.value("value").toString().compare("true") == 0){
                        ui->processRenamedFilescheckBox->click();
                    }
                }
            }
        }else if(token == QXmlStreamReader::Characters){

        }
    }
    /* Error handling. */
    if(xml.hasError()) {
        QMessageBox::critical(this,
                              "ImportMediaWindow::load_config",
                              xml.errorString(),
                              QMessageBox::Ok);
    }
    xml.clear();
    input_xml.close();
    update_combo_box(&dest_directory_queue, ui->destination_directory_combo_box, 0);
    update_combo_box(&source_directory_queue, ui->source_directory_combo_box, 0);
}

void ImportMediaWindow::write_config()
{
    QQueue<QString>::iterator iter;
    QQueue<QString>::iterator end;
    bool includeRenamedFiles = (ui->processRenamedFilescheckBox->checkState() == Qt::CheckState::Checked);
    QString config_file = QCoreApplication::applicationDirPath() + "/import_media_config.xml";
    QFile output_xml(config_file);
    if (!output_xml.open(QIODevice::WriteOnly | QIODevice::Text)){
        return;
    }
    QXmlStreamWriter stream(&output_xml);
    stream.setAutoFormatting(true);
    stream.writeStartDocument();

    stream.writeStartElement("import_media");

    iter = source_directory_queue.begin();
    end = source_directory_queue.end();
    while(iter != end){
        stream.writeStartElement("source_directory");
        stream.writeAttribute("name", (*iter));
        stream.writeEndElement();
        iter++;
    }

    iter = dest_directory_queue.begin();
    end = dest_directory_queue.end();
    while(iter != end){
        stream.writeStartElement("dest_directory");
        stream.writeAttribute("name", (*iter));
        stream.writeEndElement();
        iter++;
    }

    stream.writeStartElement("subdirectory_structure");
    stream.writeAttribute("photos", ui->photosSubdirectoryLineEdit->text());
    stream.writeAttribute("movies", ui->moviesSubdirectoryLineEdit->text());
    stream.writeEndElement();

    stream.writeStartElement("process_renamed_files");
    if(includeRenamedFiles == true){
        stream.writeAttribute("value", "true");
    }else{
        stream.writeAttribute("value", "false");
    }
    stream.writeEndElement();

    stream.writeEndDocument();
    output_xml.close();
}

void ImportMediaWindow::on_configApplyButton_clicked()
{
    write_config();
}

void ImportMediaWindow::on_pushButton_clicked()
{
    workerThread.quit();
    listerThread.quit();
}

void ImportMediaWindow::on_import_op_combo_box_currentIndexChanged(int index)
{
    ui->lcdNumber->display(0);
    ui->import_progress_bar->setMaximum(aggragateFileSize);
    ui->import_progress_bar->setValue(0);
    op_type = ImportMediaWindow::RequestTypes::ListFiles;
    if(ui->import_op_combo_box->currentText() == "Move"){
        op_type = ImportMediaWindow::RequestTypes::MoveFile;
    }else if(ui->import_op_combo_box->currentText() == "Copy"){
        op_type = ImportMediaWindow::RequestTypes::CopyFile;
    }
}

void ImportMediaWindow::on_source_directory_combo_box_activated(int index)
{
    ui->import_op_combo_box->setCurrentIndex(0);
}

void ImportMediaWindow::on_destination_directory_combo_box_activated(int index)
{
    ui->import_op_combo_box->setCurrentIndex(0);
}

void ImportMediaWindow::on_import_op_combo_box_activated(int index)
{
    ui->lcdNumber->display(0);
    ui->import_progress_bar->setValue(0);
}


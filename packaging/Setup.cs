// Standalone per-user setup. Never writes to Program Files or the registry.
using System;
using System.IO;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.IO.Compression;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Text;
[assembly:AssemblyVersion("2.0.0.16")]
[assembly:AssemblyTitle("MultStudio AI 2.0 RC 4")]
class Setup {
 const string Title="MultStudio AI 2.0 RC 4";
 static readonly string self=Assembly.GetExecutingAssembly().Location;
 static readonly string shortcut=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),Title+".lnk");
 static bool silent;
 static bool Confirm(string msg) { return MessageBox.Show(msg,Title,MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes; }
 static Stream Resource(string name) {return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);}
 static string Digest(string f) {
  using(var s=File.OpenRead(f))using(var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(s)).Replace("-","");
 }
 static string Safe(string folder,string rel) {
  var full=Path.GetFullPath(Path.Combine(folder,rel.Replace('/','\\')));
  if(!full.StartsWith(folder+"\\",StringComparison.OrdinalIgnoreCase)||rel.Contains(":")||Path.IsPathRooted(rel))throw new IOException("Invalid entry");
  var dir=Path.GetDirectoryName(full);
  while(dir!=null) {
   if(Directory.Exists(dir)&&(File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)throw new IOException("Linked directory");
   dir=Path.GetDirectoryName(dir);
  }
  return full;
 }
 static void Shortcut(string exe,bool remove) {
  SetLink(shortcut,exe,remove);
 }
 static void SetLink(string shortcut,string exe,bool remove) {
  if(File.Exists(shortcut)!=remove)return;
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  dynamic sc=shell.CreateShortcut(shortcut);
  if(remove) {
   if(string.Equals((string)sc.TargetPath,exe,StringComparison.OrdinalIgnoreCase)) File.Delete(shortcut);
  } else {
   sc.TargetPath=exe;sc.WorkingDirectory=Path.GetDirectoryName(exe);sc.Save();
  }
 }
 static int Install(string[] args) {
  var folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","MultStudioAI-2-RC4");
  bool link=false;
  if(silent) {
   if(args.Length!=3||args[1]!="--target"||!Path.IsPathRooted(args[2]))return 4;
   folder=Path.GetFullPath(args[2]);
  } else {
   if(!Confirm("Установить / Install "+Title+"?\n"+folder+"\n\nДля монтажа нужны FFmpeg и FFprobe в PATH.\nRequires FFmpeg and FFprobe on PATH.\n\nНет загрузок и подписок. No downloads or subscriptions."))return 1;
   using(var picker=new FolderBrowserDialog()){
    picker.SelectedPath=Path.GetDirectoryName(folder);picker.Description="Выберите родительскую папку / Choose parent folder";
    if(picker.ShowDialog()!=DialogResult.OK)return 1;
    folder=Path.GetFullPath(Path.Combine(picker.SelectedPath,"MultStudioAI-2-RC4"));
   }
   link=Confirm("Создать ярлык на рабочем столе? / Create a desktop shortcut?");
  }
  folder=folder.TrimEnd('\\');
  if(folder.Length<3||folder.StartsWith(@"\\")||folder.Length>180||Path.GetPathRoot(folder).TrimEnd('\\')==folder)throw new IOException("Выберите локальную папку / Choose a local folder");
  if(Directory.Exists(folder)||File.Exists(folder))throw new IOException("Назначение уже существует / Destination exists");
  Safe(folder,"MultStudioAI.exe");
  foreach(string dll in new[]{"msvcp140","msvcp140_1","msvcp140_2","vcruntime140","vcruntime140_1"}){
   if(!File.Exists(Path.Combine(Environment.SystemDirectory,dll+".dll")))
    throw new IOException("Требуется пакет Microsoft Visual C++ x64. / Microsoft Visual C++ x64 required.\nhttps://aka.ms/vc14/vc_redist.x64.exe");
  }
  var stage=folder+".partial-"+Guid.NewGuid().ToString("N");
  Directory.CreateDirectory(stage);
  var created=new List<string>();
  try{
  using(var ms=Resource("payload")) {
   if(ms==null||!ms.CanSeek)throw new IOException("Missing embedded archive");
   using(var sha=SHA256.Create())
   using(var expected=new StreamReader(Resource("payload.sha256"),Encoding.ASCII)){
    if(BitConverter.ToString(sha.ComputeHash(ms)).Replace("-","")!=expected.ReadToEnd().Trim())
     throw new IOException("Ошибка целостности / Archive integrity check failed");
   }
   ms.Position=0;
   using(var files=new ZipArchive(ms,ZipArchiveMode.Read)) {
    if(!files.Entries.Any(e=>e.FullName=="MultStudioAI.exe")||!files.Entries.Any(e=>e.FullName=="Uninstall.exe"))throw new IOException("Incomplete archive");
    long needed=files.Entries.Sum(item=>item.Length);
    var volume=new DriveInfo(Path.GetPathRoot(stage));
    if(volume.AvailableFreeSpace<needed+32L*1024*1024)throw new IOException("Недостаточно места для распаковки / Not enough free space to extract");
    var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    foreach(var item in files.Entries){
     var entry=Safe(stage,item.FullName);
     if(!names.Add(entry)||string.IsNullOrEmpty(item.Name))throw new IOException("Unexpected entry");
     if(entry.Length>=259)throw new IOException("Выберите более короткий путь установки / Choose a shorter installation path");
    }
    foreach(var item in files.Entries){
     var path=Safe(stage,item.FullName);
     Directory.CreateDirectory(Path.GetDirectoryName(path));
     using(var input=item.Open())using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
      created.Add(path);
      input.CopyTo(output);
      if(output.Length!=item.Length)throw new IOException("Incomplete file");
     }
    }
   }
  }
  Directory.Move(stage,folder);
  }catch{
   foreach(var path in created){
    try {
     if(File.Exists(path))File.Delete(path);
     for(string dir=Path.GetDirectoryName(path);dir!=stage&&dir!=null;dir=Path.GetDirectoryName(dir)){
      if(!Directory.Exists(dir)||Directory.EnumerateFileSystemEntries(dir).Any())break;
      Directory.Delete(dir);
     }
    }catch(IOException){}
   }
   if(Directory.Exists(stage)&&!Directory.EnumerateFileSystemEntries(stage).Any())Directory.Delete(stage);
   throw;
  }
  if(link)try{Shortcut(Path.Combine(folder,"MultStudioAI.exe"),false);}catch(Exception e){MessageBox.Show("Установлено без ярлыка / Installed without shortcut. "+e.Message,Title);}
  if(!silent)MessageBox.Show("Установлено / Installed\n"+folder,Title);
  return 0;
 }
 static int Remove(string[] args) {
  bool child=args.Length==4&&args[0]=="--cleanup";
  var folder=child?Path.GetFullPath(args[1]):Path.GetDirectoryName(self);
  var origin=Safe(folder,"Uninstall.exe");
  if(!File.Exists(origin)||Digest(self)!=Digest(origin))return 6;
  if(!child){
   if(!silent&&!Confirm("Удалить только файлы программы? / Remove unchanged program files only?\n"+folder))return 1;
   var temp=Path.Combine(Path.GetTempPath(),"MultStudioRemove-"+Guid.NewGuid().ToString("N")+".exe");
   File.Copy(self,temp,false);
   var p=new ProcessStartInfo(temp,"--cleanup \""+folder+"\" "+Process.GetCurrentProcess().Id+" "+(silent?"silent":"ui"));
   p.UseShellExecute=false;p.CreateNoWindow=true;p.WorkingDirectory=Path.GetTempPath();Process.Start(p);return 0;
  }
  try{var parent=Process.GetProcessById(int.Parse(args[2]));if(!parent.WaitForExit(30000))return 5;}catch(ArgumentException){}
  var dirs=new HashSet<string>();
  using(var r=new StreamReader(Resource("files"),Encoding.UTF8)){
   string line;
   while((line=r.ReadLine())!=null) {
    var p=Safe(folder,line.Substring(65));
    if(!File.Exists(p)||(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0||Digest(p)!=line.Substring(0,64))continue;
    File.Delete(p);
    for(string dir=Path.GetDirectoryName(p);dir!=folder;dir=Path.GetDirectoryName(dir))dirs.Add(dir);
   }
  }
  if(args[3]=="ui")try{Shortcut(Path.Combine(folder,"MultStudioAI.exe"),true);}catch(Exception){MessageBox.Show("Проверьте ярлык / Check desktop shortcut",Title);}
  foreach(var dir in dirs.OrderByDescending(x=>x.Length))
   if(Directory.Exists(dir)&&!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir);
  File.Delete(origin);
  if(!Directory.EnumerateFileSystemEntries(folder).Any())Directory.Delete(folder);
  if(args[3]=="ui")MessageBox.Show("Удаление завершено / Removal complete",Title);
  return 0;
 }
 [STAThread] static int Main(string[] args){
  silent=args.Length>0&&(args[0]=="--silent"||(args[0]=="--cleanup"&&args.Length==4&&args[3]=="silent"));
  try{
#if REMOVE
   return Remove(args);
#else
   return Install(args);
#endif
  }catch(Exception e){if(!silent)MessageBox.Show(e.Message,Title);return 2;}
 }
}

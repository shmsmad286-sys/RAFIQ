import { useState, useEffect, useCallback } from "react";
import {
  Languages as LanguagesIc,
  Menu as MenuIc,
  X as XIc,
  Rocket as RocketIc,
  PlayCircle as PlayCircleIc,
  Users as UsersIc,
  ShieldCheck as ShieldCheckIc,
  CalendarDays as CalendarDaysIc,
  Building2 as Building2Ic,
  Award as AwardIc,
  GraduationCap as GraduationCapIc,
  UserPlus as UserPlusIc,
  ScanFace as ScanFaceIc,
  Fingerprint as FingerprintIc,
  PenLine as PenLineIc,
  LayoutDashboard as LayoutDashboardIc,
  Sparkles as SparklesIc,
  CalendarCheck as CalendarCheckIc,
  Target as TargetIc,
  Scale as ScaleIc,
  CheckCircle2 as CheckCircle2Ic,
  ArrowRight as ArrowRightIc,
  ArrowLeft as ArrowLeftIc,
  Mail as MailIc,
  Lock as LockIc,
  LogIn as LogInIc,
  BookOpen as BookOpenIc,
  ClipboardList as ClipboardListIc,
  FileText as FileTextIc,
  Bell as BellIc,
  Settings as SettingsIc,
  LogOut as LogOutIc,
  ChevronLeft as ChevronLeftIc,
  Search as SearchIc,
  Plus as PlusIc,
  ClipboardCheck as ClipboardCheckIc,
  User as UserIc,
  Home as HomeIc,
  BarChart3 as BarChart3Ic,
  BookMarked as BookMarkedIc,
  Check as CheckIc,
  AlertCircle as AlertCircleIc,
  HeartPulse as HeartPulseIc,
  UserCheck as UserCheckIc,
  FolderOpen as FolderOpenIc,
  Trash2 as TrashIc,
  Upload as UploadIc
} from "lucide-react";
import "./styles.css";
import { api, auth, setUnauthorizedHandler } from "./api";

/* =========================
   TRANSLATIONS
========================= */

const T = {
  ar: {
    name: "رفيق",
    login: "تسجيل الدخول",
    start: "ابدأ الآن",
    lang: "EN",
    back: "العودة للرئيسية",
    welcome: "مرحبًا بعودتك",
    welcomeSub: "سجّل الدخول إلى حسابك في رفيق للمتابعة.",
    pick: "نوع الحساب",
    roleNames: ["طالب", "معلم", "الإدارة", "ولي الأمر", "الأخصائي النفسي"],
    email: "البريد الإلكتروني",
    emailPh: "name@school.edu",
    pass: "كلمة المرور",
    userId: "الكود التعريفي (ID)",
    idPh: "مثال: STU-4821",
    hintStudent: "أدخل البريد الإلكتروني والكود التعريفي (ID) الخاص بحساب الطالب.",
    hintId: "أدخل البريد الإلكتروني والكود التعريفي (ID) الخاص بحسابك.",
    hintAdmin: "أدخل البريد الإلكتروني وكلمة المرور الخاصين بحساب الإدارة.",
    remember: "تذكّرني",
    forgot: "نسيت كلمة المرور؟",
    badge: "منصة مدرسية ذكية",
    tagline: "رفيقك الذكي خلال اليوم الدراسي.",
    heroText: "منصة واحدة تربط الطلاب والمعلمين والإدارة وأولياء الأمور والأخصائيين — مع ذكاء اصطناعي يحوّل معلومات المدرسة اليومية إلى خطة شخصية لكل طالب.",
    explore: "استكشف رفيق",
    nav: ["الأدوار", "الرحلة", "الذكاء الاصطناعي", "لوحة الطالب"],
    stats: [["طالب", "1,240"], ["دقة الحضور", "98%"], ["حصة يوميًا", "7"]],
    rolesLabel: "الأدوار",
    rolesTitle: "خمسة أدوار، نظام واحد متصل",
    rolesSub: "الإدارة تبني الأساس، المعلمون يقدمون المعلومة، الأخصائي يدعم، وأولياء الأمور يتابعون.",
    roles: [
      ["الإدارة", "تسجيل الطلاب وإنشاء الحسابات ومتابعة المدرسة."],
      ["المعلم", "تسجيل الدروس والواجبات والاختبارات ومتابعة الطلاب."],
      ["الطالب", "متابعة الحضور والدروس والواجبات والاختبارات."],
      ["ولي الأمر", "متابعة الأبناء والرد على إشعارات المدرسة."],
      ["الأخصائي النفسي", "متابعة الحالات السلبية وتقديم خطط الدعم."]
    ],
    journeyLabel: "الرحلة",
    journeyTitle: "رحلة الطالب داخل رفيق",
    journeySub: "من التسجيل إلى التخطيط الذكي والدعم المستمر.",
    steps: [
      ["تسجيل الطالب", "الإدارة تنشئ ملف الطالب."],
      ["تسجيل الوجه", "تسجيل بيانات الحضور."],
      ["الحضور", "تسجيل حضور الطالب."],
      ["تحديثات المعلم", "تسجيل الدروس والواجبات."],
      ["لوحة الطالب", "كل ما يحتاجه الطالب في مكان واحد."],
      ["المخطط الذكي", "خطة يومية شخصية ودعم نفسي."]
    ],
    aiBadge: "طبقة الذكاء الاصطناعي والدعم",
    aiTitle: "رفيق يفهم أكثر مما تراه.",
    aiText: "يجمع رفيق الحضور والدروس والواجبات ويحلل الحالات ليبني خطة يومية واضحة ودعم مستمر.",
    aiPoints: ["يعرف موعد اختبارك ويعيد ترتيب جدولك.", "يبرز مراجعة المادة الأهم أولًا.", "يكتشف المؤشرات ويتابع الدعم النفسي."],
    aiName: "رفيق الذكي",
    aiMsg: "لديك اختبار غدًا. لا تنسَ مراجعة الفيزياء.",
    dashLabel: "لوحة الطالب",
    dashTitle: "صورة من لوحة الطالب",
    dashSub: "هكذا يبدو يوم الطالب داخل رفيق.",
    student: "يوسف إبراهيم",
    grade: "الصف الحادي عشر — شبكات",
    initials: "يو",
    att: [["حاضر", 18], ["متأخر", 2], ["غائب", 1]],
    min: "د",
    schedule: [
      ["07:30", "الوصول إلى المدرسة", "30 د", 1],
      ["08:00", "الرياضيات", "45 د", 1],
      ["09:00", "الفيزياء", "45 د", 1],
      ["10:00", "اللغة الإنجليزية", "45 د", 1],
      ["16:30", "العودة إلى المنزل", "—", 0]
    ],
    ctaTitle: "جاهز لتجربة رفيق؟",
    ctaText: "ادخل إلى تجربة المدرسة الذكية المتكاملة.",
    create: "تسجيل الدخول",
    footText: "منصة واحدة تربط الطلاب والمعلمين وإدارة المدرسة وأولياء الأمور.",
    fProduct: "المنتج",
    fRoles: "الأدوار",
    fSupport: "الدعم",
    rights: "© 2026 رفيق. جميع الحقوق محفوظة.",
    dashboard: "لوحة التحكم",
    overview: "الرئيسية",
    attendance: "الحضور",
    lessons: "الدروس",
    assignments: "الواجبات",
    exams: "الامتحانات",
    results: "النتائج",
    planner: "مخطط المذاكرة",
    notifications: "الإشعارات",
    profile: "الملف الشخصي",
    classes: "الفصول",
    students: "الطلاب",
    teachers: "المعلمون",
    subjects: "المواد",
    materials: "محتوى المواد",
    management: "الإدارة",
    teachingAssignments: "توزيع المعلمين",
    supportCases: "حالات الدعم",
    myChildren: "أبنائي",
    specialistCases: "حالات الدعم النفسي",
    settings: "الإعدادات",
    logout: "تسجيل الخروج",
    welcomeDashboard: "مرحبًا",
    todaySummary: "إليك ملخص يومك الدراسي والدعم.",
    totalAttendance: "نسبة الحضور",
    pendingTasks: "واجبات معلقة",
    upcomingExams: "امتحانات قادمة",
    completedLessons: "الدروس المكتملة",
    recentActivity: "النشاط الأخير",
    upcoming: "المواعيد القادمة",
    today: "اليوم",
    subject: "المادة",
    title: "العنوان",
    dueDate: "موعد التسليم",
    status: "الحالة",
    action: "الإجراء",
    completed: "مكتمل",
    pending: "قيد الانتظار",
    submitted: "تم التسليم",
    notSubmitted: "لم يتم التسليم",
    view: "عرض",
    search: "بحث...",
    add: "إضافة",
    deleteBtn: "حذف",
    confirmDelete: "هل أنت متأكد من حذف هذا العنصر؟",
    noData: "لا توجد بيانات حاليًا.",
    demoNote: "هذه بيانات تجريبية للعرض فقط.",
    present: "حاضر",
    late: "متأخر",
    absent: "غائب",
    attendanceHistory: "سجل الحضور",
    lessonName: "اسم الدرس",
    teacher: "المعلم",
    duration: "المدة",
    examName: "اسم الامتحان",
    examDate: "تاريخ الامتحان",
    score: "الدرجة",
    studyToday: "خطة اليوم",
    priority: "الأولوية",
    high: "عالية",
    medium: "متوسطة",
    low: "منخفضة",
    markDone: "تم الإنجاز",
    myClasses: "فصولي",
    myStudents: "طلابي",
    createLesson: "إضافة درس",
    createAssignment: "إضافة واجب",
    createExam: "إضافة امتحان",
    className: "اسم الفصل",
    studentName: "اسم الطالب",
    teacherName: "اسم المعلم",
    userCode: "الكود (ID)",
    adminSummary: "ملخص إدارة المدرسة",
    totalStudents: "إجمالي الطلاب",
    totalTeachers: "إجمالي المعلمين",
    totalClasses: "إجمالي الفصول",
    systemAttendance: "الحضور اليوم",
    managementTitle: "إدارة المدرسة",
    recentStudents: "أحدث الطلاب",
    recentTeachers: "أحدث المعلمين",
    notificationText: "لديك إشعار جديد.",
    profileName: "الاسم",
    profileEmail: "البريد الإلكتروني",
    gradeLabel: "الصف الدراسي",
    save: "حفظ التغييرات",
    noNotifications: "لا توجد إشعارات جديدة.",
    menu: "القائمة",
    school: "مدرسة RAFIQ",
    logoutConfirm: "هل تريد تسجيل الخروج؟",
    date: "التاريخ",
    time: "الوقت",
    checkIn: "دخول",
    checkOut: "خروج",
    loading: "جاري التحميل...",
    retry: "إعادة المحاولة",
    signingIn: "جاري تسجيل الدخول...",
    loginError: "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
    loginErrorId: "البريد الإلكتروني أو الكود التعريفي (ID) غير صحيح.",
    networkError: "تعذر الاتصال بالخادم. تأكد أن الـ API شغال.",
    sessionExpired: "انتهت الجلسة، سجّل الدخول مرة أخرى.",
    cancel: "إلغاء",
    saveBtn: "حفظ",
    sessions: "جلسات الحضور",
    sessionType: "النوع",
    academicYear: "العام الدراسي",
    assignedDate: "تاريخ التكليف",
    maxScore: "الدرجة العظمى",
    gradeLevel: "المرحلة",
    section: "الشعبة",
    subjectName: "اسم المادة",
    subjectCode: "كود المادة",
    startTime: "وقت البدء",
    description: "الوصف",
    fileUrl: "ملف الماتريال",
    openFile: "فتح/تحميل الملف",
    phone: "رقم الهاتف",
    dateOfBirth: "تاريخ الميلاد",
    distribution: "التوزيع",
    wholeClass: "كل الفصل",
    selectedStudents: "طلاب محددون",
    addStudent: "إضافة طالب",
    addTeacher: "إضافة معلم",
    addSubject: "إضافة مادة",
    addClass: "إضافة فصل",
    addMaterial: "رفع ماتريال",
    addTeachingAssignment: "إضافة توزيع",
    triggerType: "نوع المؤشر",
    supportPlan: "خطة الدعم النفسي",
    notes: "ملاحظات",
    respond: "الرد",
    parents: "أولياء الأمور",
    specialists: "الأخصائيون النفسيون",
    earlyWarnings: "الإنذارات المبكرة",
    missedLessons: "الدروس الفائتة",
    addParent: "إضافة ولي أمر",
    linkParent: "ربط ولي أمر بطالب",
    addSpecialist: "إضافة أخصائي",
    addSupportCase: "فتح حالة دعم",
    addSession: "إنشاء جلسة حضور",
    publishLesson: "نشر الدرس",
    generateAiPlan: "توليد خطة ذكية",
    askAi: "اسأل الذكاء الاصطناعي",
    quickQuiz: "اختبار تدريبي",
    caseType: "نوع الحالة",
    relationship: "صلة القرابة",
    preferredContact: "وسيلة التواصل المفضلة",
    weeklyReports: "التقارير الأسبوعية",
    markViewed: "تأكيد القراءة",
    pendingReview: "حالات تحتاج مراجعة",
    confirmAbsent: "اعتماد غياب",
    confirmPresent: "اعتماد حضور"
  },

  en: {
    name: "Rafiq",
    login: "Log in",
    start: "Get started",
    lang: "عربي",
    back: "Back to home",
    welcome: "Welcome back",
    welcomeSub: "Log in to your Rafiq account to continue.",
    pick: "Account type",
    roleNames: ["Student", "Teacher", "Admin", "Parent", "Specialist"],
    email: "Email address",
    emailPh: "name@school.edu",
    pass: "Password",
    userId: "ID Code",
    idPh: "e.g. STU-4821",
    hintStudent: "Enter your student account email and ID code.",
    hintId: "Enter your account email and ID code.",
    hintAdmin: "Enter your administration email and password.",
    remember: "Remember me",
    forgot: "Forgot password?",
    badge: "Smart school platform",
    tagline: "Your smart companion through the school day.",
    heroText: "One platform connecting students, teachers, admin, parents, and specialists — with AI that turns daily school data into a personal plan for every student.",
    explore: "Explore Rafiq",
    nav: ["Roles", "Journey", "AI", "Student Dashboard"],
    stats: [["Students", "1,240"], ["Attendance accuracy", "98%"], ["Daily classes", "7"]],
    rolesLabel: "Roles",
    rolesTitle: "Five roles, one connected system",
    rolesSub: "Admin builds foundation, teachers deliver content, specialist supports, and parents engage.",
    roles: [
      ["Administration", "Register students, create accounts and manage the school."],
      ["Teacher", "Manage lessons, assignments, exams and students."],
      ["Student", "Follow attendance, lessons, assignments and exams."],
      ["Parent", "Track children and respond to school notifications."],
      ["Specialist", "Monitor negative cases and provide support plans."]
    ],
    journeyLabel: "Journey",
    journeyTitle: "The student journey in Rafiq",
    journeySub: "From registration to smart planning and ongoing support.",
    steps: [
      ["Student registration", "Admin creates the student profile."],
      ["Face enrollment", "Attendance registration."],
      ["Attendance", "Student attendance is recorded."],
      ["Teacher updates", "Lessons and assignments are added."],
      ["Student dashboard", "Everything in one place."],
      ["Smart planner", "A personal daily plan and support."]
    ],
    aiBadge: "AI & Support Layer",
    aiTitle: "Rafiq understands more than it sees.",
    aiText: "Rafiq combines attendance, lessons, homework and deadlines to build a clear daily plan and support structure.",
    aiPoints: ["Reschedules your plan before an exam.", "Highlights important subjects.", "Tracks support indicators."],
    aiName: "Rafiq AI",
    aiMsg: "You have an exam tomorrow. Remember to review Physics.",
    dashLabel: "Student dashboard",
    dashTitle: "A glimpse of the student dashboard",
    dashSub: "This is how a student's day looks inside Rafiq.",
    student: "Youssef Ibrahim",
    grade: "Grade 11 — Networks",
    initials: "YI",
    att: [["Present", 18], ["Late", 2], ["Absent", 1]],
    min: "min",
    schedule: [
      ["07:30", "Arrive at school", "30 min", 1],
      ["08:00", "Mathematics", "45 min", 1],
      ["09:00", "Physics", "45 min", 1],
      ["10:00", "English", "45 min", 1],
      ["16:30", "Head home", "—", 0]
    ],
    ctaTitle: "Ready to try Rafiq?",
    ctaText: "Explore the complete smart school experience.",
    create: "Log in",
    footText: "One platform connecting students, teachers, admin, and parents.",
    fProduct: "Product",
    fRoles: "Roles",
    fSupport: "Support",
    rights: "© 2026 Rafiq. All rights reserved.",
    dashboard: "Dashboard",
    overview: "Overview",
    attendance: "Attendance",
    lessons: "Lessons",
    assignments: "Assignments",
    exams: "Exams",
    results: "Results",
    planner: "Study Planner",
    notifications: "Notifications",
    profile: "Profile",
    classes: "Classes",
    students: "Students",
    teachers: "Teachers",
    subjects: "Subjects",
    materials: "Materials",
    management: "Management",
    teachingAssignments: "Teaching Assignments",
    supportCases: "Support Cases",
    myChildren: "My Children",
    specialistCases: "Psychological Support Cases",
    settings: "Settings",
    logout: "Log out",
    welcomeDashboard: "Welcome",
    todaySummary: "Here is your school day summary.",
    totalAttendance: "Attendance rate",
    pendingTasks: "Pending assignments",
    upcomingExams: "Upcoming exams",
    completedLessons: "Completed lessons",
    recentActivity: "Recent activity",
    upcoming: "Upcoming",
    today: "Today",
    subject: "Subject",
    title: "Title",
    dueDate: "Due date",
    status: "Status",
    action: "Action",
    completed: "Completed",
    pending: "Pending",
    submitted: "Submitted",
    notSubmitted: "Not submitted",
    view: "View",
    search: "Search...",
    add: "Add",
    deleteBtn: "Delete",
    confirmDelete: "Are you sure you want to delete this item?",
    noData: "No data available.",
    demoNote: "This is sample data for demonstration only.",
    present: "Present",
    late: "Late",
    absent: "Absent",
    attendanceHistory: "Attendance history",
    lessonName: "Lesson name",
    teacher: "Teacher",
    duration: "Duration",
    examName: "Exam name",
    examDate: "Exam date",
    score: "Score",
    studyToday: "Today's plan",
    priority: "Priority",
    high: "High",
    medium: "Medium",
    low: "Low",
    markDone: "Mark done",
    myClasses: "My classes",
    myStudents: "My students",
    createLesson: "Add lesson",
    createAssignment: "Add assignment",
    createExam: "Add exam",
    className: "Class name",
    studentName: "Student name",
    teacherName: "Teacher name",
    userCode: "ID Code",
    adminSummary: "School management summary",
    totalStudents: "Total students",
    totalTeachers: "Total teachers",
    totalClasses: "Total classes",
    systemAttendance: "Today's attendance",
    managementTitle: "School management",
    recentStudents: "Recent students",
    recentTeachers: "Recent teachers",
    notificationText: "You have a new notification.",
    profileName: "Name",
    profileEmail: "Email",
    gradeLabel: "Grade",
    save: "Save changes",
    noNotifications: "No new notifications.",
    menu: "Menu",
    school: "RAFIQ School",
    logoutConfirm: "Do you want to log out?",
    date: "Date",
    time: "Time",
    checkIn: "Check-in",
    checkOut: "Check-out",
    loading: "Loading...",
    retry: "Retry",
    signingIn: "Signing in...",
    loginError: "Incorrect email or password.",
    loginErrorId: "Incorrect email or ID code.",
    networkError: "Cannot reach the server. Make sure the API is running.",
    sessionExpired: "Session expired, please log in again.",
    cancel: "Cancel",
    saveBtn: "Save",
    sessions: "Attendance sessions",
    sessionType: "Type",
    academicYear: "Academic year",
    assignedDate: "Assigned date",
    maxScore: "Max score",
    gradeLevel: "Grade level",
    section: "Section",
    subjectName: "Subject name",
    subjectCode: "Subject code",
    startTime: "Start time",
    description: "Description",
    fileUrl: "Material File",
    openFile: "Open/Download File",
    phone: "Phone number",
    dateOfBirth: "Date of Birth",
    distribution: "Distribution",
    wholeClass: "Whole class",
    selectedStudents: "Selected students",
    addStudent: "Add student",
    addTeacher: "Add teacher",
    addSubject: "Add subject",
    addClass: "Add class",
    addMaterial: "Upload material",
    addTeachingAssignment: "Add teaching assignment",
    triggerType: "Trigger type",
    supportPlan: "Support plan",
    notes: "Notes",
    respond: "Respond",
    parents: "Parents",
    specialists: "Specialists",
    earlyWarnings: "Early Warnings",
    missedLessons: "Missed Lessons",
    addParent: "Add Parent",
    linkParent: "Link Parent to Student",
    addSpecialist: "Add Specialist",
    addSupportCase: "Open Support Case",
    addSession: "Create Session",
    publishLesson: "Publish Lesson",
    generateAiPlan: "Generate AI Plan",
    askAi: "Ask AI",
    quickQuiz: "Practice Quiz",
    caseType: "Case Type",
    relationship: "Relationship",
    preferredContact: "Preferred Contact",
    weeklyReports: "Weekly Reports",
    markViewed: "Mark Viewed",
    pendingReview: "Pending Review",
    confirmAbsent: "Confirm Absent",
    confirmPresent: "Confirm Present"
  }
};

/* =========================
   ICONS & COMMON COMPONENTS
========================= */

const roleIcons = [GraduationCapIc, AwardIc, Building2Ic, UsersIc, HeartPulseIc];
const stepIcons = [UserPlusIc, ScanFaceIc, FingerprintIc, PenLineIc, LayoutDashboardIc, SparklesIc];
const aiIcons = [CalendarCheckIc, TargetIc, ScaleIc];

const menuIcons = {
  overview: LayoutDashboardIc,
  attendance: CalendarCheckIc,
  lessons: BookOpenIc,
  assignments: ClipboardListIc,
  exams: FileTextIc,
  results: BarChart3Ic,
  planner: CalendarDaysIc,
  notifications: BellIc,
  profile: UserIc,
  settings: SettingsIc,
  classes: Building2Ic,
  students: UsersIc,
  teachers: GraduationCapIc,
  subjects: BookMarkedIc,
  materials: FolderOpenIc,
  teachingAssignments: ClipboardCheckIc,
  supportCases: UserCheckIc,
  myChildren: UsersIc,
  specialistCases: HeartPulseIc,
  parents: UsersIc,
  specialists: HeartPulseIc,
  earlyWarnings: AlertCircleIc,
  missedLessons: BookOpenIc
};

function Logo({ t, dark }) {
  return (
    <div className="logo">
      <span className={"logo-mark" + (dark ? " light" : "")}>
        <i /><b />
      </span>
      <span><strong>RAFIQ</strong><small>{t.name}</small></span>
    </div>
  );
}

function LangBtn({ lang, setLang, t }) {
  return (
    <button className="btn outline sm" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
      {t.lang}<LanguagesIc size={16} />
    </button>
  );
}

function Head({ id, label, title, sub }) {
  return (
    <div className="head" id={id}>
      <span className="label">{label}</span>
      <h2>{title}</h2>
      <p>{sub}</p>
    </div>
  );
}

function Field({ label, icon: FieldIcon, ...props }) {
  return (
    <label className="field">
      <span>{label}</span>
      <div className="input"><input {...props} />{FieldIcon && <FieldIcon size={16} />}</div>
    </label>
  );
}

/* =========================
   LANDING PAGE
========================= */

function Nav({ t, lang, setLang, go }) {
  const [open, setOpen] = useState(false);
  const ids = ["roles", "journey", "ai", "dashboard"];

  const jump = (id) => {
    setOpen(false);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <header className="nav">
      <div className="nav-bar">
        <Logo t={t} />
        <nav className="nav-links">
          {t.nav.map((n, i) => <a key={i} onClick={() => jump(ids[i])}>{n}</a>)}
        </nav>
        <div className="nav-actions">
          <button className="icon-btn menu" onClick={() => setOpen(!open)}>
            {open ? <XIc size={20} /> : <MenuIc size={22} />}
          </button>
          <button className="btn primary sm" onClick={() => go("login")}>{t.start}</button>
          <button className="link" onClick={() => go("login")}>{t.login}</button>
          <LangBtn lang={lang} setLang={setLang} t={t} />
        </div>
      </div>
      {open && (
        <div className="drawer">
          {t.nav.map((n, i) => <a key={i} onClick={() => jump(ids[i])}>{n}</a>)}
          <hr />
          <LangBtn lang={lang} setLang={setLang} t={t} />
          <button className="btn outline sm full" onClick={() => go("login")}>{t.login}</button>
          <button className="btn primary sm full" onClick={() => go("login")}>{t.start}</button>
        </div>
      )}
    </header>
  );
}

function Home({ t, go }) {
  const statIcons = [UsersIc, ShieldCheckIc, CalendarDaysIc];

  return (
    <>
      <section className="hero">
        <div className="hero-in">
          <span className="pill">{t.badge}<SparklesIc size={14} color="#f0c35a" /></span>
          <h1><span className="gold">{t.name}</span><span className="sep"> | </span>RAFIQ</h1>
          <p className="sub">{t.tagline}</p>
          <p className="lead">{t.heroText}</p>
          <div className="row">
            <button className="btn primary" onClick={() => go("login")}><RocketIc size={18} />{t.start}</button>
            <button className="btn ghost" onClick={() => document.getElementById("roles")?.scrollIntoView({ behavior: "smooth" })}>
              <PlayCircleIc size={18} />{t.explore}
            </button>
          </div>
          <div className="stats">
            {[2, 1, 0].map(i => {
              const StatIcon = statIcons[i];
              return <div className="stat" key={i}><span className="ic"><StatIcon size={18} /></span><b>{t.stats[i][1]}</b><small>{t.stats[i][0]}</small></div>;
            })}
          </div>
        </div>
      </section>

      <section className="sec">
        <Head id="roles" label={t.rolesLabel} title={t.rolesTitle} sub={t.rolesSub} />
        <div className="grid3">
          {t.roles.map(([h, p], i) => {
            const RoleIcon = roleIcons[i];
            return <div className="card" key={i}><span className={"ic big c" + (i % 3)}><RoleIcon size={22} /></span><h3>{h}</h3><p>{p}</p></div>;
          })}
        </div>
      </section>

      <section className="sec alt">
        <Head id="journey" label={t.journeyLabel} title={t.journeyTitle} sub={t.journeySub} />
        <div className="grid3 steps">
          {t.steps.map(([h, p], i) => {
            const StepIcon = stepIcons[i];
            return <div className="card step" key={i}><div className="step-top"><span className="ic dark"><StepIcon size={20} /></span><em>0{i + 1}</em></div><h3>{h}</h3><p>{p}</p></div>;
          })}
        </div>
      </section>

      <section className="sec ai">
        <div className="ai-text" id="ai">
          <span className="pill gold-pill"><SparklesIc size={14} />{t.aiBadge}</span>
          <h2>{t.aiTitle}</h2><p>{t.aiText}</p>
          <ul>{t.aiPoints.map((p, i) => { const AiIcon = aiIcons[i]; return <li key={i}><span className="ic teal"><AiIcon size={18} /></span>{p}</li>; })}</ul>
        </div>
        <div className="ai-visual"><div className="bubble"><div className="bubble-h"><span className="ic gold"><SparklesIc size={14} /></span><strong>✦ {t.aiName}</strong></div><p>{t.aiMsg}</p></div></div>
      </section>

      <section className="sec alt">
        <Head id="dashboard" label={t.dashLabel} title={t.dashTitle} sub={t.dashSub} />
        <div className="dash">
          <div className="dash-top"><span className="avatar">{t.initials}</span><div><h3>{t.student}</h3><small>{t.grade}</small></div></div>
          <div className="att">{t.att.map(([l, n], i) => <div className="att-c" key={i}><b>{n}</b><small>{l}</small></div>)}</div>
          <div className="tip"><SparklesIc size={14} />{t.aiMsg}</div>
          {t.schedule.map(([time, title, dur, on], i) => <div className="slot" key={i}><span className="time">{time}</span><i className={on ? "on" : ""} /><span className="slot-t">{title}</span><small>{dur}</small></div>)}
        </div>
      </section>

      <section className="sec">
        <div className="cta"><h2>{t.ctaTitle}</h2><p>{t.ctaText}</p><div className="row">
          <button className="btn gold" onClick={() => go("login")}><UserPlusIc size={18} />{t.create}</button>
          <button className="btn ghost" onClick={() => go("login")}>{t.login}</button>
        </div></div>
      </section>

      <footer className="foot">
        <Logo t={t} dark /><p>{t.footText}</p>
        <div className="fcols">
          <div><h4>{t.fProduct}</h4>{t.nav.map((n, i) => <a key={i}>{n}</a>)}</div>
          <div><h4>{t.fRoles}</h4>{t.roles.map(([n]) => <a key={n}>{n}</a>)}</div>
          <div><h4>{t.fSupport}</h4><a onClick={() => go("login")}>{t.login}</a><a onClick={() => go("login")}>{t.create}</a><a>support@rafiq.school</a></div>
        </div>
        <div className="rights">{t.rights}</div>
      </footer>
    </>
  );
}

/* =========================
   HELPERS
========================= */

const ACCOUNT_TYPES = ["Student", "Teacher", "Admin", "Parent", "Specialist"];

function errText(e, t) {
  if (e?.code === "NETWORK") return t.networkError;
  if (e?.code === "EXPIRED") return t.sessionExpired;
  return e?.message || t.networkError;
}

function fmtTime(v) {
  if (!v) return "—";
  const s = String(v);
  if (s.includes("T")) {
    const d = new Date(s);
    return isNaN(d) ? s : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return s.slice(0, 5);
}

const DONE_STATES = ["completed", "complete", "submitted", "done"];

function isDone(raw) {
  return DONE_STATES.includes(String(raw || "").toLowerCase());
}

function statusType(raw) {
  const s = String(raw || "").toLowerCase();
  if (["present", ...DONE_STATES].includes(s)) return "success";
  if (["late", "pending", "assigned", "in progress", "in_progress", "pending_parent", "admin_meeting_required"].includes(s)) return "warning";
  if (["absent", "skipped", "missed", "overdue", "specialist_psychological_support"].includes(s)) return "danger";
  return "neutral";
}

function statusLabel(raw, t) {
  if (!raw) return "—";
  const key = String(raw).toLowerCase();
  return ["present", "late", "absent", "completed", "pending"].includes(key) ? t[key] : raw;
}

/* =========================
   AUTHENTICATION UI
========================= */

function Auth({ t, lang, setLang, go, onLogin, notice }) {
  const [role, setRole] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const BackIcon = lang === "ar" ? ArrowRightIc : ArrowLeftIc;

  const usesIdCode = role === 0 || role === 1;
  const isAdminRole = !usesIdCode;

  const submit = async (e) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);

    setBusy(true);
    setError("");

    try {
      const res = await api("/auth/login", {
        method: "POST",
        body: {
          email: String(form.get("email")).trim(),
          password: String(form.get("password")).trim(),
          account_type: ACCOUNT_TYPES[role]
        }
      });

      auth.setSession(res.access_token, res.user);
      onLogin(res.user);
    } catch (ex) {
      if (ex.status === 401) {
        setError(isAdminRole ? t.loginError : t.loginErrorId);
      } else {
        setError(errText(ex, t));
      }
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <div className="auth-in">
        <div className="auth-top"><Logo t={t} /><LangBtn lang={lang} setLang={setLang} t={t} /></div>
        <a className="back" onClick={() => go("home")}><BackIcon size={14} />{t.back}</a>
        <h1>{t.welcome}</h1>
        <p className="muted">{t.welcomeSub}</p>

        <span className="lbl">{t.pick}</span>
        <div className="tabs" style={{ gridTemplateColumns: "repeat(5, 1fr)" }}>
          {t.roleNames.map((name, i) => {
            const RoleIcon = roleIcons[i];
            return (
              <button
                type="button"
                key={i}
                className={role === i ? "on" : ""}
                onClick={() => { setRole(i); setError(""); }}
                title={name}
              >
                <RoleIcon size={16} />
                <small style={{ fontSize: "10px", overflow: "hidden", textOverflow: "ellipsis" }}>{name}</small>
              </button>
            );
          })}
        </div>

        <form onSubmit={submit}>
          {notice && <p className="err-msg">{notice}</p>}
          <div className="hint">
            {!usesIdCode ? t.hintAdmin : (role === 0 ? t.hintStudent : t.hintId)}
          </div>

          <Field
            label={t.email}
            type="email"
            name="email"
            placeholder={t.emailPh}
            icon={MailIc}
            required
            autoComplete="username"
          />

          {isAdminRole ? (
            <Field
              label={t.pass}
              type="password"
              name="password"
              placeholder="••••••••"
              icon={LockIc}
              required
              autoComplete="current-password"
            />
          ) : (
            <Field
              label={t.userId}
              type="text"
              name="password"
              placeholder={t.idPh}
              icon={FingerprintIc}
              required
            />
          )}

          <div className="between">
            <label className="check"><input type="checkbox" />{t.remember}</label>
            {isAdminRole && <span className="green">{t.forgot}</span>}
          </div>

          <button className="btn dark full" type="submit" disabled={busy}>
            <LogInIc size={16} />{busy ? t.signingIn : t.login}
          </button>
          {error && <p className="err-msg">{error}</p>}
        </form>
      </div>
    </div>
  );
}

/* =========================
   DASHBOARD COMPONENTS
========================= */

function StatCard({ icon: StatIcon, title, value, note }) {
  return (
    <div className="rf-stat">
      <div className="rf-stat-icon"><StatIcon size={21} /></div>
      <div><p>{title}</p><strong>{value}</strong><small>{note}</small></div>
    </div>
  );
}

function DataTable({ columns, rows, t }) {
  return (
    <div className="rf-table-wrap">
      <table className="rf-table">
        <thead><tr>{columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.length ? rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>) :
            <tr><td colSpan={columns.length}>{t.noData}</td></tr>}
        </tbody>
      </table>
    </div>
  );
}

function Status({ children, type = "neutral" }) {
  return <span className={"rf-status " + type}>{children}</span>;
}

function Panel({ title, children, action }) {
  return <section className="rf-panel"><div className="rf-panel-head"><h3>{title}</h3>{action}</div>{children}</section>;
}

function FormModal({ title, fields, onSubmit, onClose, t }) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(fields.map(f => [f.name, f.default ?? ""]))
  );
  const [files, setFiles] = useState({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const setValue = (name, value) => setValues(old => ({ ...old, [name]: value }));
  const setFileValue = (name, file) => setFiles(old => ({ ...old, [name]: file }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");

    try {
      const hasFile = fields.some(f => f.type === "file");
      if (hasFile) {
        const formData = new FormData();
        for (const f of fields) {
          if (f.type === "file") {
            if (files[f.name]) formData.append(f.name, files[f.name]);
          } else {
            let v = values[f.name];
            if (typeof v === "string") v = v.trim();
            if (v !== "" && v !== undefined) formData.append(f.name, v);
          }
        }
        await onSubmit(formData);
      } else {
        const payload = {};
        for (const f of fields) {
          let v = values[f.name];
          if (typeof v === "string") v = v.trim();
          if (v !== "" && v !== undefined) {
            if (f.type === "checkbox") payload[f.name] = Boolean(v);
            else payload[f.name] = f.num ? Number(v) : v;
          }
        }
        await onSubmit(payload);
      }
      onClose();
    } catch (ex) {
      setErr(errText(ex, t));
      setBusy(false);
    }
  };

  return (
    <div className="rf-modal-overlay" onClick={onClose}>
      <form className="rf-modal" onClick={e => e.stopPropagation()} onSubmit={submit}>
        <div className="rf-modal-head">
          <h3>{title}</h3>
          <button type="button" className="rf-close-btn" onClick={onClose}><XIc size={18} /></button>
        </div>

        {fields.map(f => (
          <label className="rf-field" key={f.name}>
            <span>{f.label}{f.required && " *"}</span>
            {f.type === "select" ? (
              <select value={values[f.name]} required={f.required} onChange={e => setValue(f.name, e.target.value)}>
                <option value="">—</option>
                {f.options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : f.type === "file" ? (
              <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <input
                  type="file"
                  required={f.required}
                  onChange={e => setFileValue(f.name, e.target.files[0])}
                  style={{ padding: "6px" }}
                />
                <UploadIc size={18} color="#2d7270" />
              </div>
            ) : (
              <input
                type={f.type || "text"}
                value={values[f.name]}
                required={f.required}
                minLength={f.minLength}
                step={f.type === "number" ? "any" : undefined}
                onChange={e => setValue(f.name, e.target.value)}
              />
            )}
          </label>
        ))}

        {err && <p className="err-msg">{err}</p>}

        <div className="rf-modal-actions">
          <button type="button" className="rf-action ghost" onClick={onClose}>{t.cancel}</button>
          <button type="submit" className="rf-action" disabled={busy}>{busy ? t.loading : t.saveBtn}</button>
        </div>
      </form>
    </div>
  );
}

function Dashboard({ t, lang, setLang, user, go, onLogout }) {
  const role = Math.max(0, ACCOUNT_TYPES.indexOf(user.account_type));
  const isStudent = role === 0;
  const isTeacher = role === 1;
  const isAdmin = role === 2;
  const isParent = role === 3;
  const isSpecialist = role === 4;

  const roleTitle = t.roleNames[role];
  const initials = (user.name || "?").split(/\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();

  const [active, setActive] = useState("overview");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [search, setSearch] = useState("");
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [modal, setModal] = useState(null);

  const sections = isStudent
    ? ["overview", "attendance", "lessons", "missedLessons", "assignments", "exams", "planner", "notifications", "profile"]
    : isTeacher
      ? ["overview", "classes", "students", "materials", "lessons", "assignments", "exams", "notifications", "profile"]
      : isParent
        ? ["overview", "myChildren", "notifications", "profile"]
        : isSpecialist
          ? ["overview", "specialistCases", "notifications", "profile"]
          : ["overview", "students", "teachers", "parents", "specialists", "classes", "subjects", "materials", "teachingAssignments", "lessons", "supportCases", "earlyWarnings", "attendance", "notifications", "profile"];

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);

    const requests = {
      notifications: "/notifications/my"
    };

    if (!isParent && !isSpecialist) {
      requests.classes = "/classes/";
      requests.subjects = "/subjects/";
      requests.teachers = "/teachers/";
      requests.ta = "/teaching-assignments/";
      requests.assignments = "/assignments/";
      requests.exams = "/exams/";
      requests.materials = "/materials/";
      requests.lessons = "/lessons";
    }

    if (isStudent) {
      requests.attendance = `/attendance/students/${user.id}`;
      requests.plans = "/study-planner/plans";
      requests.missed = "/catchup/my-missed-lessons";
    } else if (isParent) {
      requests.children = "/parent-portal/children";
      requests.parentReports = "/parent-portal/reports";
    } else if (isSpecialist) {
      requests.cases = "/support-cases/";
    } else {
      requests.students = "/students";
      requests.cases = "/support-cases/";
    }
    if (isAdmin) {
      requests.sessions = "/attendance/sessions";
      requests.pendingReview = "/attendance/pending-review";
      requests.specialists = "/specialists/";
      requests.parents = "/parent-portal/parents";
      requests.earlyWarnings = "/early-warnings";
    }

    const entries = Object.entries(requests);
    const results = await Promise.allSettled(entries.map(([, path]) => api(path)));

    const next = {};
    let firstError = null;

    results.forEach((r, i) => {
      const key = entries[i][0];
      if (r.status === "fulfilled") {
        next[key] = r.value;
      } else {
        next[key] = [];
        if (!firstError && !["materials", "notifications", "missed", "lessons", "pendingReview", "earlyWarnings", "parentReports"].includes(key)) firstError = r.reason;
      }
    });

    if (isStudent) {
      const [blockResults, detailResults] = await Promise.all([
        Promise.allSettled((next.plans || []).map(p => api(`/study-planner/plans/${p.study_plan_id}/blocks`))),
        Promise.allSettled((next.assignments || []).map(a => api(`/assignments/${a.assignment_id}`)))
      ]);

      next.blocks = blockResults.flatMap(r => (r.status === "fulfilled" ? r.value : []));
      next.taskStatus = {};
      detailResults.forEach(r => {
        if (r.status === "fulfilled") {
          const mine = r.value.students?.[0];
          if (mine) next.taskStatus[r.value.assignment_id] = mine.status;
        }
      });
    }

    setData(next);
    if (firstError) setError(firstError);
    setLoading(false);
  }, [isStudent, isParent, isSpecialist, isAdmin, user.id]);

  useEffect(() => { load(); }, [load]);

  const d = (key) => data[key] || [];
  const find = (key, field, id) => d(key).find(x => x[field] === id);
  const subjectName = (id) => find("subjects", "subject_id", id)?.subject_name || "—";
  const className = (id) => find("classes", "class_id", id)?.class_name || "—";
  const teacherName = (id) => find("teachers", "teacher_id", id)?.name || (isTeacher && id === user.id ? user.name : "—");
  const taSubject = (taId) => subjectName(find("ta", "teaching_assignment_id", taId)?.subject_id);

  const today = new Date().toLocaleDateString("en-CA");
  const inAWeek = new Date(Date.now() + 7 * 86400000).toLocaleDateString("en-CA");

  const upcomingExams = d("exams")
    .filter(x => x.exam_date >= today)
    .sort((a, b) => a.exam_date.localeCompare(b.exam_date));

  const pendingTasks = d("assignments").filter(a => !isDone(data.taskStatus?.[a.assignment_id]));

  const notifications = [
    ...upcomingExams
      .filter(x => x.exam_date <= inAWeek)
      .map(x => ({ key: "e" + x.exam_id, title: `${t.exams}: ${x.exam_title}`, text: `${taSubject(x.teaching_assignment_id)} · ${x.exam_date}` })),
    ...d("assignments")
      .filter(a => a.due_date >= today && a.due_date <= inAWeek && (!isStudent || !isDone(data.taskStatus?.[a.assignment_id])))
      .map(a => ({ key: "a" + a.assignment_id, title: `${t.assignments}: ${a.title}`, text: `${taSubject(a.teaching_assignment_id)} · ${a.due_date}` }))
  ];

  const title = t[active] || t.dashboard;

  const goSection = (section) => {
    setActive(section);
    setMobileMenu(false);
    setSearch("");
  };

  const handleDelete = async (path, idValue) => {
    if (!window.confirm(t.confirmDelete)) return;
    try {
      await api(`${path}/${idValue}`, { method: "DELETE" });
      await load();
    } catch (ex) {
      setError(ex);
    }
  };

  const DeleteBtn = ({ path, id }) => (
    <button
      type="button"
      className="rf-action ghost"
      style={{ color: "#bd515b", background: "#fdebed", padding: "6px 10px" }}
      onClick={() => handleDelete(path, id)}
      title={t.deleteBtn}
    >
      <TrashIc size={14} />{t.deleteBtn}
    </button>
  );

  const classOptions = d("classes").map(c => ({ value: c.class_id, label: c.class_name }));
  const subjectOptions = d("subjects").map(s => ({ value: s.subject_id, label: s.subject_name }));
  const teacherOptions = d("teachers").map(x => ({ value: x.teacher_id, label: x.name }));
  const taOptions = d("ta").map(x => ({
    value: x.teaching_assignment_id,
    label: `${subjectName(x.subject_id)} — ${className(x.class_id)} (${x.academic_year})`
  }));

  const post = (path) => async (formData) => {
    await api(path, { method: "POST", body: formData });
    await load();
  };

  // النماذج المحدثة بالكامل لتشمل كافة البيانات المطلوبة لكل عنصر (طالب، معلم، ماتريال، إلخ)
  const forms = {
    student: {
      title: t.addStudent,
      submit: post("/students"),
      fields: [
        { name: "name", label: t.studentName, required: true, minLength: 2 },
        { name: "email", label: t.email, type: "email", required: true },
        { name: "class_id", label: t.className, type: "select", num: true, options: classOptions },
        { name: "phone_number", label: t.phone },
        { name: "date_of_birth", label: t.dateOfBirth, type: "date" }
      ]
    },
    teacher: {
      title: t.addTeacher,
      submit: post("/teachers/"),
      fields: [
        { name: "name", label: t.teacherName, required: true, minLength: 2 },
        { name: "email", label: t.email, type: "email", required: true },
        { name: "password", label: t.pass, type: "password", required: true, minLength: 8 },
        { name: "phone_number", label: t.phone }
      ]
    },
    subject: {
      title: t.addSubject,
      submit: post("/subjects/"),
      fields: [
        { name: "subject_name", label: t.subjectName, required: true },
        { name: "subject_code", label: t.subjectCode, required: true }
      ]
    },
    material: {
      title: t.addMaterial,
      submit: post("/materials/"),
      fields: [
        { name: "subject_id", label: t.subject, type: "select", num: true, required: true, options: subjectOptions },
        { name: "title", label: t.title, required: true },
        { name: "description", label: t.description },
        { name: "file", label: t.fileUrl, type: "file", required: true } // تحويل الحقل إلى رفع ملف حقيقي
      ]
    },
    class: {
      title: t.addClass,
      submit: post("/classes/"),
      fields: [
        { name: "class_name", label: t.className, required: true, minLength: 2 },
        { name: "grade_level", label: t.gradeLevel, required: true },
        { name: "section", label: t.section }
      ]
    },
    teachingAssignment: {
      title: t.addTeachingAssignment,
      submit: post("/teaching-assignments/"),
      fields: [
        { name: "teacher_id", label: t.teacher, type: "select", num: true, required: true, options: teacherOptions },
        { name: "subject_id", label: t.subject, type: "select", num: true, required: true, options: subjectOptions },
        { name: "class_id", label: t.className, type: "select", num: true, required: true, options: classOptions },
        { name: "academic_year", label: t.academicYear, required: true, default: "2026-2027" }
      ]
    },
    exam: {
      title: t.createExam,
      submit: post("/exams/"),
      fields: [
        { name: "teaching_assignment_id", label: t.lessonName, type: "select", num: true, required: true, options: taOptions },
        { name: "exam_title", label: t.examName, required: true },
        { name: "exam_date", label: t.examDate, type: "date", required: true },
        { name: "start_time", label: t.startTime, type: "time" },
        { name: "duration", label: t.duration, type: "number", num: true },
        { name: "max_score", label: t.maxScore, type: "number", num: true },
        { name: "description", label: t.description }
      ]
    },
    assignment: {
      title: t.createAssignment,
      submit: async (payload) => {
        payload.distribution_type = "Whole_Class";
        await api("/assignments/", { method: "POST", body: payload });
        await load();
      },
      fields: [
        { name: "teaching_assignment_id", label: t.lessonName, type: "select", num: true, required: true, options: taOptions },
        { name: "title", label: t.title, required: true },
        { name: "description", label: t.description },
        { name: "assigned_date", label: t.assignedDate, type: "date", required: true, default: today },
        { name: "due_date", label: t.dueDate, type: "date", required: true },
        { name: "max_score", label: t.maxScore, type: "number", num: true }
      ]
    },
    parent: {
      title: t.addParent,
      submit: post("/parent-portal/parents"),
      fields: [
        { name: "name", label: t.profileName, required: true, minLength: 2 },
        { name: "email", label: t.email, type: "email", required: true },
        { name: "password", label: t.pass, type: "password", required: true, minLength: 8 },
        { name: "phone_number", label: t.phone },
        { name: "preferred_contact_method", label: t.preferredContact, type: "select", options: [
          { value: "In-App", label: "In-App" },
          { value: "Phone", label: "Phone" },
          { value: "Email", label: "Email" },
          { value: "In-Person", label: "In-Person" }
        ]}
      ]
    },
    linkParent: {
      title: t.linkParent,
      submit: post("/parent-portal/link"),
      fields: [
        { name: "student_id", label: t.students, type: "select", num: true, required: true, options: d("students").map(s => ({ value: s.student_id, label: `${s.name} (${s.student_code || s.student_id})` })) },
        { name: "parent_id", label: t.parents, type: "select", num: true, required: true, options: d("parents").map(p => ({ value: p.parent_id, label: `${p.name} (${p.email})` })) },
        { name: "relationship", label: t.relationship, type: "select", required: true, options: [
          { value: "Father", label: "Father" },
          { value: "Mother", label: "Mother" },
          { value: "Guardian", label: "Guardian" },
          { value: "Other", label: "Other" }
        ]}
      ]
    },
    specialist: {
      title: t.addSpecialist,
      submit: post("/specialists/"),
      fields: [
        { name: "name", label: t.profileName, required: true, minLength: 2 },
        { name: "email", label: t.email, type: "email", required: true },
        { name: "password", label: t.pass, type: "password", required: true, minLength: 8 },
        { name: "phone_number", label: t.phone }
      ]
    },
    lesson: {
      title: t.createLesson,
      submit: post("/lessons"),
      fields: [
        { name: "teaching_assignment_id", label: t.teachingAssignments, type: "select", num: true, required: true, options: taOptions },
        { name: "lesson_title", label: t.lessonName, required: true },
        { name: "lesson_date", label: t.date, type: "date", required: true, default: today },
        { name: "description", label: t.description },
        { name: "learning_objectives", label: "Learning Objectives" }
      ]
    },
    supportCase: {
      title: t.addSupportCase,
      submit: post("/support-cases/"),
      fields: [
        { name: "student_id", label: t.students, type: "select", num: true, required: true, options: isStudent ? [{ value: user.id, label: user.name }] : d("students").map(s => ({ value: s.student_id, label: s.name })) },
        { name: "case_type", label: t.caseType, type: "select", required: true, options: [
          { value: "Academic", label: "Academic" },
          { value: "Attendance", label: "Attendance" },
          { value: "Wellbeing", label: "Wellbeing" },
          { value: "Other", label: "Other" }
        ]},
        { name: "priority", label: t.priority, type: "select", options: [
          { value: "Low", label: t.low },
          { value: "Medium", label: t.medium },
          { value: "High", label: t.high }
        ]},
        { name: "summary", label: t.notes }
      ]
    },
    session: {
      title: t.addSession,
      submit: post("/attendance/sessions"),
      fields: [
        { name: "class_id", label: t.className, type: "select", num: true, required: true, options: classOptions },
        { name: "session_date", label: t.date, type: "date", required: true, default: today },
        { name: "session_type", label: t.sessionType, type: "select", required: true, options: [
          { value: "Daily", label: "Daily" },
          { value: "Class", label: "Class" }
        ]}
      ]
    }
  };

  const AddBtn = ({ kind, label }) => (
    <button className="rf-action" onClick={() => setModal(forms[kind])}><PlusIc size={16} />{label}</button>
  );

  const toggleBlock = async (block) => {
    const status = block.status === "Completed" ? "Pending" : "Completed";
    try {
      await api(`/study-planner/blocks/${block.block_id}`, { method: "PATCH", body: { status } });
      setData(old => ({
        ...old,
        blocks: old.blocks.map(b => (b.block_id === block.block_id ? { ...b, status } : b))
      }));
    } catch (ex) {
      setError(ex);
    }
  };

  const Table = (columns, rows) => <DataTable t={t} columns={columns} rows={rows} />;

  const renderOverview = () => {
    const att = d("attendance");
    const attended = att.filter(a => ["present", "late"].includes(String(a.status).toLowerCase())).length;
    const attRate = att.length ? Math.round((attended / att.length) * 100) + "%" : "—";

    return (
      <>
        <div className="rf-welcome">
          <div><span>{t.school}</span><h2>{t.welcomeDashboard} {user.name} 👋</h2><p>{t.todaySummary}</p></div>
          <div className="rf-date"><CalendarDaysIc size={17} />{new Date().toLocaleDateString(lang === "ar" ? "ar-EG" : "en-US", { weekday: "long", day: "numeric", month: "long" })}</div>
        </div>

        {isStudent ? (
          <>
            <div className="rf-stats">
              <StatCard icon={CalendarCheckIc} title={t.totalAttendance} value={attRate} note={`${att.length} ${t.attendance}`} />
              <StatCard icon={ClipboardListIc} title={t.pendingTasks} value={pendingTasks.length} note={`${d("assignments").length} ${t.assignments}`} />
              <StatCard icon={FileTextIc} title={t.upcomingExams} value={upcomingExams.length} note={upcomingExams[0]?.exam_date || "—"} />
              <StatCard icon={BookMarkedIc} title={t.subjects} value={d("subjects").length} note={`${d("ta").length} ${t.lessons}`} />
            </div>
            <div className="rf-columns">
              <Panel title={t.upcoming}>
                {upcomingExams.slice(0, 3).map(x => <div className="rf-list-item" key={x.exam_id}><span className="rf-list-icon"><FileTextIc size={18} /></span><div><b>{x.exam_title}</b><small>{taSubject(x.teaching_assignment_id)} · {x.exam_date}</small></div><Status type="warning">{t.pending}</Status></div>)}
                {upcomingExams.length === 0 && <p className="muted">{t.noData}</p>}
              </Panel>
              <Panel title={t.recentActivity}>
                {d("assignments").slice(0, 3).map(x => {
                  const st = data.taskStatus?.[x.assignment_id];
                  return <div className="rf-list-item" key={x.assignment_id}><span className="rf-list-icon"><ClipboardListIc size={18} /></span><div><b>{x.title}</b><small>{taSubject(x.teaching_assignment_id)} · {x.due_date}</small></div><Status type={statusType(st)}>{statusLabel(st, t)}</Status></div>;
                })}
                {d("assignments").length === 0 && <p className="muted">{t.noData}</p>}
              </Panel>
            </div>
          </>
        ) : isParent ? (
          <div className="rf-columns">
            <Panel title={t.myChildren}>
              {d("children").map(c => <div className="rf-list-item" key={c.student_id}><span className="rf-list-icon"><UserIc size={18} /></span><div><b>{c.name}</b><small>{c.class_name || "—"} · {c.email}</small></div></div>)}
              {d("children").length === 0 && <p className="muted">{t.noData}</p>}
            </Panel>
          </div>
        ) : isSpecialist ? (
          <div className="rf-columns">
            <Panel title={t.specialistCases}>
              {d("cases").map(c => <div className="rf-list-item" key={c.case_id}><span className="rf-list-icon"><HeartPulseIc size={18} /></span><div><b>#{c.case_id} (Student #{c.student_id})</b><small>{c.case_type} · {c.priority} · {c.status}</small></div><Status type={statusType(c.status)}>{c.status}</Status></div>)}
              {d("cases").length === 0 && <p className="muted">{t.noData}</p>}
            </Panel>
          </div>
        ) : isTeacher ? (
          <>
            <div className="rf-stats">
              <StatCard icon={UsersIc} title={t.myStudents} value={d("students").length} note={t.students} />
              <StatCard icon={Building2Ic} title={t.myClasses} value={d("classes").length} note={t.classes} />
              <StatCard icon={FolderOpenIc} title={t.materials} value={d("materials").length} note={t.subjects} />
              <StatCard icon={ClipboardListIc} title={t.assignments} value={d("assignments").length} note={`${d("exams").length} ${t.exams}`} />
            </div>
          </>
        ) : (
          <>
            <div className="rf-stats">
              <StatCard icon={UsersIc} title={t.totalStudents} value={d("students").length} note={t.students} />
              <StatCard icon={GraduationCapIc} title={t.totalTeachers} value={d("teachers").length} note={t.teachers} />
              <StatCard icon={Building2Ic} title={t.totalClasses} value={d("classes").length} note={t.classes} />
              <StatCard icon={BookMarkedIc} title={t.subjects} value={d("subjects").length} note={`${d("materials").length} ${t.materials}`} />
            </div>
          </>
        )}
      </>
    );
  };

  const renderContent = () => {
    if (loading && Object.keys(data).length === 0) {
      return <Panel title={title}><p className="muted">{t.loading}</p></Panel>;
    }

    if (active === "overview") return renderOverview();

    if (active === "myChildren") {
      const childrenRows = data.children?.children || d("children");
      const reports = data.parentReports?.reports || d("parentReports");
      return (
        <>
          <Panel title={t.myChildren}>{Table(
            [t.studentName, t.email, t.className, t.phone],
            childrenRows.map(c => [c.name, c.email, c.class_name || "—", c.phone_number || "—"])
          )}</Panel>
          <Panel title={t.weeklyReports}>{Table(
            [t.studentName, t.date, t.status, t.action],
            reports.map(r => [
              r.student_name || r.student_id,
              `${r.week_start_date} – ${r.week_end_date}`,
              <Status type={statusType(r.status)}>{r.status}</Status>,
              r.status !== "Viewed" ? (
                <button className="rf-action sm" onClick={async () => { await api(`/parent-portal/reports/${r.report_id}/viewed`, { method: "PATCH" }); await load(); }}>
                  {t.markViewed}
                </button>
              ) : "✓"
            ])
          )}</Panel>
        </>
      );
    }

    if (active === "specialistCases" || active === "supportCases") {
      return <Panel title={t.supportCases} action={<AddBtn kind="supportCase" label={t.addSupportCase} />}>{Table(
        ["#ID", t.studentName, t.caseType, t.priority, t.status, t.notes],
        d("cases").map(c => [
          c.case_id,
          c.student_id,
          c.case_type || "—",
          c.priority || "—",
          <Status type={statusType(c.status)}>{c.status}</Status>,
          c.summary || "—"
        ])
      )}</Panel>;
    }

    if (active === "attendance") {
      if (isAdmin) {
        const pending = data.pendingReview?.pending_cases || [];
        return (
          <>
            <Panel title={t.sessions} action={<AddBtn kind="session" label={t.addSession} />}>{Table(
              [t.date, t.className, t.sessionType, t.time],
              d("sessions").map(s => [
                s.session_date,
                className(s.class_id),
                s.session_type,
                `${fmtTime(s.start_time)} – ${fmtTime(s.end_time)}`
              ])
            )}</Panel>
            <Panel title={t.pendingReview}>{Table(
              [t.studentName, t.className, t.status, t.action],
              pending.map(p => [
                p.student_name,
                className(p.class_id),
                <Status type="warning">{p.verification_status}</Status>,
                <div style={{ display: "flex", gap: "6px" }}>
                  <button className="rf-action sm" onClick={async () => {
                    await api("/attendance/confirm-review", { method: "POST", body: { reviews: [{ session_id: p.session_id, student_id: p.student_id, final_status: "Present" }] } });
                    await load();
                  }}>{t.confirmPresent}</button>
                  <button className="rf-action ghost sm" onClick={async () => {
                    await api("/attendance/confirm-review", { method: "POST", body: { reviews: [{ session_id: p.session_id, student_id: p.student_id, final_status: "Absent" }] } });
                    await load();
                  }}>{t.confirmAbsent}</button>
                </div>
              ])
            )}</Panel>
          </>
        );
      }
      return <Panel title={t.attendanceHistory}>{Table(
        [t.date, t.status, t.checkIn, t.checkOut],
        d("attendance").map(x => [x.session_date, <Status type={statusType(x.status)}>{statusLabel(x.status, t)}</Status>, fmtTime(x.check_in_time), fmtTime(x.check_out_time)])
      )}</Panel>;
    }

    if (active === "lessons") {
      return <Panel title={t.lessons} action={!isStudent && <AddBtn kind="lesson" label={t.createLesson} />}>{Table(
        [t.lessonName, t.subject, t.date, t.status, ...(isTeacher || isAdmin ? [t.action] : [])],
        d("lessons").map(l => [
          l.lesson_title,
          taSubject(l.teaching_assignment_id),
          l.lesson_date,
          <Status type={statusType(l.status)}>{l.status}</Status>,
          ...(isTeacher || isAdmin ? [
            l.status !== "Published" ? (
              <button className="rf-action sm" onClick={async () => { await api(`/lessons/${l.lesson_id}/publish`, { method: "POST", body: {} }); await load(); }}>
                {t.publishLesson}
              </button>
            ) : "✓"
          ] : [])
        ])
      )}</Panel>;
    }

    if (active === "missedLessons") {
      const missed = data.missed?.missed_lessons || [];
      return <Panel title={t.missedLessons}>{Table(
        [t.lessonName, t.subject, t.date, t.status, t.action],
        missed.map(m => [
          m.lesson_title,
          m.subject_name,
          m.absence_date || m.lesson_date,
          <Status type={statusType(m.status)}>{m.status}</Status>,
          <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
            {m.status !== "Completed" && (
              <button className="rf-action sm" onClick={async () => { await api(`/catchup/${m.catchup_id}/progress`, { method: "PATCH", body: { status: "Completed" } }); await load(); }}>
                {t.markDone}
              </button>
            )}
            <button className="rf-action ghost sm" onClick={async () => { await api("/ai/chat/start", { method: "POST", body: { lesson_id: m.lesson_id, subject_id: m.subject_id, catchup_id: m.catchup_id } }); alert("AI Assistant session started!"); }}>
              {t.askAi}
            </button>
            <button className="rf-action ghost sm" onClick={async () => { await api("/quizzes/request", { method: "POST", body: { lesson_id: m.lesson_id, question_count: 5 } }); alert("Practice quiz requested!"); }}>
              {t.quickQuiz}
            </button>
          </div>
        ])
      )}</Panel>;
    }

    if (active === "parents") {
      return <Panel title={t.parents} action={
        <div style={{ display: "flex", gap: "8px" }}>
          <AddBtn kind="parent" label={t.addParent} />
          <AddBtn kind="linkParent" label={t.linkParent} />
        </div>
      }>{Table(
        [t.profileName, t.email, t.phone, t.preferredContact, t.status],
        d("parents").map(p => [p.name, p.email, p.phone_number || "—", p.preferred_contact_method || "—", <Status type="success">{p.account_status}</Status>])
      )}</Panel>;
    }

    if (active === "specialists") {
      return <Panel title={t.specialists} action={<AddBtn kind="specialist" label={t.addSpecialist} />}>{Table(
        [t.profileName, t.email, t.phone, t.status, t.action],
        d("specialists").map(s => [s.name, s.email, s.phone_number || "—", <Status type="success">{s.account_status}</Status>, <DeleteBtn path="/specialists" id={s.specialist_id} />])
      )}</Panel>;
    }

    if (active === "earlyWarnings") {
      return <Panel title={t.earlyWarnings}>{Table(
        [t.studentName, t.triggerType, t.priority, t.status, t.action],
        d("earlyWarnings").map(w => [
          w.student_name || w.student_id,
          w.rule_code || w.indicator_type,
          w.severity,
          <Status type={statusType(w.status)}>{w.status}</Status>,
          w.status === "New" ? (
            <button className="rf-action sm" onClick={async () => {
              await api(`/early-warnings/${w.alert_id}/review`, { method: "PATCH", body: { status: "Under Review", action_taken: "Monitor_Only" } });
              await load();
            }}>{t.view}</button>
          ) : (w.action_taken || "✓")
        ])
      )}</Panel>;
    }

    if (active === "materials") {
      return <Panel title={t.materials} action={<AddBtn kind="material" label={t.addMaterial} />}>
        {Table(
          [t.title, t.subject, t.description, t.fileUrl, t.action],
          d("materials").map(m => [
            m.title,
            subjectName(m.subject_id),
            m.description || "—",
            m.file_url ? <a href={`http://localhost:8000/${m.file_url}`} target="_blank" rel="noreferrer" style={{ color: "#2d7270", fontWeight: 600 }}>{t.openFile}</a> : "—",
            <DeleteBtn path="/materials" id={m.material_id} />
          ])
        )}
      </Panel>;
    }

    if (active === "assignments") {
      const rows = d("assignments").map(a => {
        const st = data.taskStatus?.[a.assignment_id];
        return [
          a.title,
          taSubject(a.teaching_assignment_id),
          a.due_date,
          isStudent
            ? <Status type={statusType(st)}>{statusLabel(st, t)}</Status>
            : a.distribution_type === "Whole_Class" ? t.wholeClass : t.selectedStudents,
          ...(!isStudent && !isParent ? [<DeleteBtn path="/assignments" id={a.assignment_id} />] : [])
        ];
      });
      return <Panel title={t.assignments} action={!isStudent && !isParent && <AddBtn kind="assignment" label={t.createAssignment} />}>
        {Table([t.title, t.subject, t.dueDate, isStudent ? t.status : t.distribution, ...(!isStudent && !isParent ? [t.action] : [])], rows)}
      </Panel>;
    }

    if (active === "exams") {
      return <Panel title={t.exams} action={!isStudent && !isParent && <AddBtn kind="exam" label={t.createExam} />}>{Table(
        [t.examName, t.subject, t.examDate, t.startTime, t.maxScore, ...(!isStudent && !isParent ? [t.action] : [])],
        d("exams").map(x => [
          x.exam_title,
          taSubject(x.teaching_assignment_id),
          x.exam_date,
          fmtTime(x.start_time),
          x.max_score ?? "—",
          ...(!isStudent && !isParent ? [<DeleteBtn path="/exams" id={x.exam_id} />] : [])
        ])
      )}</Panel>;
    }

    if (active === "planner") {
      const blocks = d("blocks");
      return <Panel title={t.studyToday} action={
        <button className="rf-action" onClick={async () => {
          const end = new Date(Date.now() + 6 * 86400000).toLocaleDateString("en-CA");
          await api("/study-planner/request-ai-plan", { method: "POST", body: { week_start_date: today, week_end_date: end } });
          alert("AI study plan requested!");
        }}><SparklesIc size={16} />{t.generateAiPlan}</button>
      }>
        {blocks.map(b => (
          <div className={"rf-plan " + (b.status === "Completed" ? "done" : "")} key={b.block_id}>
            <span className="rf-plan-time">{b.scheduled_date}<br />{fmtTime(b.start_time)} – {fmtTime(b.end_time)}</span>
            <div className="rf-plan-main"><b>{b.activity_title}</b><small>{b.activity_type} · {statusLabel(b.status, t)}</small></div>
            <button className="rf-check" title={t.markDone} onClick={() => toggleBlock(b)}>
              {b.status === "Completed" ? <CheckIc size={18} /> : <CheckCircle2Ic size={18} />}
            </button>
          </div>
        ))}
        {blocks.length === 0 && <p className="muted">{t.noData}</p>}
      </Panel>;
    }

    if (active === "notifications") {
      const apiNotifs = d("notifications");
      return <Panel title={t.notifications}>
        {apiNotifs.map(n => <div className="rf-list-item" key={"api-" + n.recipient_id}>
          <span className="rf-list-icon"><BellIc size={18} /></span>
          <div><b>{n.title}</b><small>{n.message}</small></div>
          {!n.is_read && <button className="rf-action ghost sm" onClick={async () => { await api(`/notifications/${n.recipient_id}/read`, { method: "PATCH" }); await load(); }}>✓</button>}
        </div>)}
        {notifications.map(n => <div className="rf-list-item" key={n.key}>
          <span className="rf-list-icon"><BellIc size={18} /></span>
          <div><b>{n.title}</b><small>{n.text}</small></div>
        </div>)}
        {apiNotifs.length === 0 && notifications.length === 0 && <p className="muted">{t.noNotifications}</p>}
      </Panel>;
    }

    if (active === "profile") {
      return <Panel title={t.profile}>
        <div className="rf-profile"><div className="rf-avatar">{initials}</div><div><h3>{user.name}</h3><p>{roleTitle}</p></div></div>
        <div className="rf-profile-grid">
          <label>{t.profileName}<input readOnly value={user.name || ""} /></label>
          <label>{t.profileEmail}<input readOnly value={user.email || ""} /></label>
        </div>
      </Panel>;
    }

    if (active === "classes") {
      return <Panel title={isAdmin ? t.classes : t.myClasses} action={isAdmin && <AddBtn kind="class" label={t.addClass} />}>{Table(
        [t.className, t.gradeLevel, t.section, ...(isAdmin ? [t.action] : [])],
        d("classes").map(x => [
          x.class_name,
          x.grade_level,
          x.section || "—",
          ...(isAdmin ? [<DeleteBtn path="/classes" id={x.class_id} />] : [])
        ])
      )}</Panel>;
    }

    if (active === "students") {
      const q = search.toLowerCase();
      const list = d("students").filter(x =>
        x.name.toLowerCase().includes(q) ||
        (x.email || "").toLowerCase().includes(q) ||
        (x.student_code || "").toLowerCase().includes(q)
      );
      return <Panel title={t.students} action={isAdmin && <AddBtn kind="student" label={t.addStudent} />}>
        <div className="rf-search"><SearchIc size={17} /><input placeholder={t.search} value={search} onChange={e => setSearch(e.target.value)} /></div>
        {Table(
          [t.userCode, t.studentName, t.email, t.className, t.phone, ...(isAdmin ? [t.action] : [])],
          list.map(x => [
            <code>{x.student_code || `STU-${x.student_id}`}</code>,
            x.name,
            x.email,
            className(x.class_id),
            x.phone_number || "—",
            ...(isAdmin ? [<DeleteBtn path="/students" id={x.student_id} />] : [])
          ])
        )}
      </Panel>;
    }

    if (active === "teachers") {
      return <Panel title={t.teachers} action={isAdmin && <AddBtn kind="teacher" label={t.addTeacher} />}>{Table(
        [t.userCode, t.teacherName, t.email, t.phone, ...(isAdmin ? [t.action] : [])],
        d("teachers").map(x => [
          <code>{x.teacher_code || `TCH-${x.teacher_id}`}</code>,
          x.name,
          x.email,
          x.phone_number || "—",
          ...(isAdmin ? [<DeleteBtn path="/teachers" id={x.teacher_id} />] : [])
        ])
      )}</Panel>;
    }

    if (active === "subjects") {
      return <Panel title={t.subjects} action={isAdmin && <AddBtn kind="subject" label={t.addSubject} />}>{Table(
        [t.subjectName, t.subjectCode, ...(isAdmin ? [t.action] : [])],
        d("subjects").map(x => [
          x.subject_name,
          x.subject_code,
          ...(isAdmin ? [<DeleteBtn path="/subjects" id={x.subject_id} />] : [])
        ])
      )}</Panel>;
    }

    if (active === "teachingAssignments") {
      return <Panel title={t.teachingAssignments} action={isAdmin && <AddBtn kind="teachingAssignment" label={t.addTeachingAssignment} />}>{Table(
        [t.teacher, t.subject, t.className, t.academicYear, ...(isAdmin ? [t.action] : [])],
        d("ta").map(x => [
          teacherName(x.teacher_id),
          subjectName(x.subject_id),
          className(x.class_id),
          x.academic_year,
          ...(isAdmin ? [<DeleteBtn path="/teaching-assignments" id={x.teaching_assignment_id} />] : [])
        ])
      )}</Panel>;
    }

    return <Panel title={title}><p className="muted">{t.noData}</p></Panel>;
  };

  return (
    <div className="rf-app" dir={lang === "ar" ? "rtl" : "ltr"}>
      <aside className={"rf-sidebar " + (mobileMenu ? "open" : "")}>
        <div className="rf-brand"><Logo t={t} /><button className="rf-close" onClick={() => setMobileMenu(false)}><XIc /></button></div>
        <div className="rf-user"><div className="rf-avatar">{initials}</div><div><b>{user.name}</b><small>{roleTitle}</small></div></div>
        <small className="rf-menu-label">{t.menu}</small>
        <nav className="rf-menu">
          {sections.map(section => {
            const SectionIcon = menuIcons[section] || LayoutDashboardIc;
            return <button key={section} className={active === section ? "active" : ""} onClick={() => goSection(section)}>
              <SectionIcon size={18} /><span>{t[section]}</span>{active === section && <ChevronLeftIc size={16} />}
            </button>;
          })}
        </nav>
        <div className="rf-sidebar-bottom">
          <button onClick={() => go("home")}><HomeIc size={18} />{t.back}</button>
          <button onClick={onLogout}><LogOutIc size={18} />{t.logout}</button>
        </div>
      </aside>

      {mobileMenu && <div className="rf-overlay" onClick={() => setMobileMenu(false)} />}

      <main className="rf-main">
        <header className="rf-topbar">
          <button className="rf-mobile-menu" onClick={() => setMobileMenu(true)}><MenuIc /></button>
          <div className="rf-breadcrumb"><span>{t.dashboard}</span><ChevronLeftIc size={15} /><b>{title}</b></div>
          <div className="rf-top-actions">
            <LangBtn lang={lang} setLang={setLang} t={t} />
            <button className="rf-notify" onClick={() => goSection("notifications")}><BellIc size={19} />{notifications.length > 0 && <i />}</button>
            <div className="rf-top-avatar">{initials}</div>
          </div>
        </header>

        <div className="rf-content">
          <div className="rf-page-heading"><div><span>{t.dashboard}</span><h1>{title}</h1></div></div>
          {error && <div className="rf-error"><AlertCircleIc size={16} />{errText(error, t)}<button className="rf-action" onClick={load}>{t.retry}</button></div>}
          {renderContent()}
        </div>
      </main>

      {modal && <FormModal key={modal.title} title={modal.title} fields={modal.fields} onSubmit={modal.submit} onClose={() => setModal(null)} t={t} />}
    </div>
  );
}

const dashboardCSS = `
.rf-app{min-height:100vh;background:#f4f7f8;color:#172d3a;display:flex;font-family:inherit}
.rf-sidebar{width:260px;background:#102b3a;color:#fff;min-height:100vh;padding:22px 16px;display:flex;flex-direction:column;flex-shrink:0}
.rf-brand{display:flex;align-items:center;justify-content:space-between;padding:0 8px 25px;border-bottom:1px solid #ffffff20}
.rf-sidebar .logo strong{color:#fff}.rf-sidebar .logo small{color:#d3b56b}
.rf-user{display:flex;align-items:center;gap:12px;padding:22px 8px;border-bottom:1px solid #ffffff20}
.rf-user b,.rf-user small{display:block}.rf-user small{color:#a9bdc7;margin-top:5px;font-size:12px}
.rf-avatar,.rf-top-avatar{width:42px;height:42px;border-radius:14px;background:#d9b967;color:#102b3a;display:grid;place-items:center;font-weight:800}
.rf-menu-label{color:#8ca6b2;padding:20px 10px 10px}
.rf-menu{display:grid;gap:5px}
.rf-menu button,.rf-sidebar-bottom button{display:flex;align-items:center;gap:12px;border:0;background:transparent;color:#c8d6dc;padding:12px;border-radius:10px;text-align:start;cursor:pointer;font:inherit;width:100%;font-size:14px}
.rf-menu button:hover,.rf-menu button.active{background:#214556;color:#f0cf7c}
.rf-menu button span{flex:1}
.rf-sidebar-bottom{margin-top:auto;border-top:1px solid #ffffff20;padding-top:15px}
.rf-sidebar-bottom button:hover{color:#f0cf7c}
.rf-main{flex:1;min-width:0}
.rf-topbar{height:76px;background:#fff;border-bottom:1px solid #e6ecee;display:flex;align-items:center;justify-content:space-between;padding:0 30px}
.rf-breadcrumb{display:flex;align-items:center;gap:10px;color:#82939b;font-size:13px}
.rf-breadcrumb b{color:#173344}
.rf-top-actions{display:flex;align-items:center;gap:18px}
.rf-top-actions .btn{color:#193847}
.rf-notify{border:0;background:#f3f6f7;border-radius:12px;width:40px;height:40px;display:grid;place-items:center;position:relative;color:#244657;cursor:pointer}
.rf-notify i{position:absolute;top:8px;right:9px;width:7px;height:7px;background:#d7ad53;border-radius:50%}
.rf-top-avatar{width:38px;height:38px;border-radius:50%}
.rf-content{padding:30px;max-width:1500px;margin:auto}
.rf-page-heading{display:flex;align-items:center;justify-content:space-between;margin-bottom:25px;gap:15px}
.rf-page-heading span{font-size:12px;color:#8a9aa1}
.rf-page-heading h1{font-size:27px;margin:6px 0 0;color:#173344}
.rf-error{display:flex;align-items:center;gap:10px;background:#fdebed;color:#a8434c;padding:12px 14px;border-radius:10px;margin-bottom:18px;font-size:13px}
.rf-error .rf-action{margin-inline-start:auto}
.rf-welcome{display:flex;justify-content:space-between;align-items:center;background:linear-gradient(120deg,#123548,#1b5360);padding:27px;border-radius:17px;color:white;margin-bottom:22px;gap:15px}
.rf-welcome span{color:#e5c97f;font-size:12px}
.rf-welcome h2{margin:8px 0;font-size:24px}
.rf-welcome p{margin:0;color:#d0e0e5;font-size:14px}
.rf-date{display:flex;align-items:center;gap:8px;background:#ffffff18;padding:10px 13px;border-radius:10px;font-size:13px}
.rf-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin-bottom:22px}
.rf-stat{background:#fff;border:1px solid #e8edef;border-radius:15px;padding:19px;display:flex;gap:14px;align-items:flex-start}
.rf-stat-icon,.rf-list-icon{width:42px;height:42px;display:grid;place-items:center;border-radius:12px;background:#edf5f4;color:#2d7270;flex-shrink:0}
.rf-stat p{margin:0 0 7px;color:#788b94;font-size:12px}
.rf-stat strong{display:block;font-size:25px;color:#183b4b}
.rf-stat small{display:block;color:#9aa8ad;margin-top:5px;font-size:11px}
.rf-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.rf-panel{background:#fff;border:1px solid #e7edef;border-radius:15px;padding:20px;margin-bottom:18px;min-width:0}
.rf-panel-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;gap:12px}
.rf-panel-head h3{margin:0;color:#193b4a;font-size:17px}
.rf-list-item{display:flex;align-items:center;gap:12px;padding:13px 0;border-bottom:1px solid #eef1f2;min-width:0}
.rf-list-item:last-child{border-bottom:0}
.rf-list-item>div{flex:1;min-width:0}
.rf-list-item b{display:block;font-size:13px;color:#294654}
.rf-list-item small{display:block;color:#92a0a5;font-size:11px;margin-top:5px}
.rf-status{font-size:11px;padding:6px 9px;border-radius:20px;white-space:nowrap}
.rf-status.success{background:#e8f6ef;color:#268354}
.rf-status.warning{background:#fff4df;color:#a87b26}
.rf-status.danger{background:#fdebed;color:#bd515b}
.rf-status.neutral{background:#eef2f4;color:#6d818b}
.rf-table-wrap{overflow:auto}
.rf-table{border-collapse:collapse;width:100%;min-width:480px;text-align:start}
.rf-table th{font-size:12px;color:#7f929a;background:#f6f8f9;font-weight:600;text-align:start}
.rf-table td,.rf-table th{padding:14px 13px;border-bottom:1px solid #edf0f1}
.rf-table td{font-size:13px;color:#38515d}
.rf-plan{display:flex;align-items:center;gap:15px;padding:15px 5px;border-bottom:1px solid #edf0f1}
.rf-plan-time{font-size:12px;color:#2d7774;min-width:110px}
.rf-plan-main{flex:1}
.rf-plan-main b,.rf-plan-main small{display:block}
.rf-plan-main b{font-size:14px}
.rf-plan-main small{color:#95a2a7;font-size:11px;margin-top:5px}
.rf-plan.done .rf-plan-main b{text-decoration:line-through;color:#94a3a8}
.rf-check{border:0;background:#edf5f1;color:#2d8b62;border-radius:9px;padding:8px;cursor:pointer}
.rf-action{display:inline-flex;align-items:center;gap:7px;background:#143c4c;color:#fff;border:0;border-radius:9px;padding:9px 13px;font-size:12px;cursor:pointer}
.rf-action:hover{background:#236273}
.rf-action:disabled{opacity:.6;cursor:not-allowed}
.rf-action.ghost{background:#edf3f4;color:#24495a}
.rf-search{display:flex;align-items:center;gap:9px;border:1px solid #e2e9eb;border-radius:10px;padding:9px 12px;margin-bottom:15px;color:#84979e;max-width:300px}
.rf-search input{border:0;outline:0;width:100%;font:inherit;padding:0}
.rf-profile{display:flex;align-items:center;gap:15px;padding:15px 0 25px}
.rf-profile .rf-avatar{width:65px;height:65px;border-radius:18px}
.rf-profile h3{margin:0 0 6px}
.rf-profile p{margin:0;color:#82939a;font-size:13px}
.rf-profile-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin-bottom:20px}
.rf-profile-grid label{font-size:12px;color:#778990}
.rf-profile-grid input{display:block;width:100%;box-sizing:border-box;padding:12px;margin-top:7px;border:1px solid #e0e7e9;border-radius:9px;font:inherit}
.rf-mobile-menu,.rf-close{display:none}
.rf-overlay{display:none}
.rf-modal-overlay{position:fixed;inset:0;background:#071b25a6;z-index:50;display:grid;place-items:center;padding:16px}
.rf-modal{background:#fff;border-radius:16px;padding:22px;width:100%;max-width:460px;max-height:90vh;overflow:auto;display:grid;gap:14px;margin:0}
.rf-modal-head{display:flex;justify-content:space-between;align-items:center}
.rf-modal-head h3{margin:0;color:#193b4a}
.rf-close-btn{border:0;background:#edf3f4;border-radius:9px;width:34px;height:34px;display:grid;place-items:center;cursor:pointer;color:#24495a}
.rf-field{display:grid;gap:7px;font-size:13px;color:#4a6370}
.rf-field input,.rf-field select{padding:11px 12px;border:1px solid #e0e7e9;border-radius:9px;font:inherit;font-size:14px;background:#fff}
.rf-modal-actions{display:flex;justify-content:flex-end;gap:10px;margin-top:4px}
.err-msg{color:#a8434c;background:#fdebed;border-radius:8px;padding:10px 12px;font-size:13px;text-align:center}
.btn:disabled{opacity:.65;cursor:not-allowed}
@media(max-width:1000px){.rf-sidebar{width:225px}.rf-stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:720px){
.rf-app{display:block}.rf-sidebar{position:fixed;z-index:30;top:0;bottom:0;right:0;left:auto;width:280px;transform:translateX(110%);transition:.25s;overflow:auto}
.rf-app[dir="ltr"] .rf-sidebar{right:auto;left:0;transform:translateX(-110%)}
.rf-sidebar.open{transform:translateX(0)!important}
.rf-overlay{display:block;position:fixed;inset:0;background:#071b25a6;z-index:20}
.rf-mobile-menu,.rf-close{display:grid;place-items:center;border:0;background:#edf3f4;color:#24495a;border-radius:9px;width:38px;height:38px;cursor:pointer}
.rf-topbar{padding:0 14px;height:65px;gap:10px}
.rf-breadcrumb{flex:1;font-size:11px}
.rf-content{padding:20px 14px}
.rf-page-heading{align-items:flex-start;flex-direction:column}
.rf-page-heading h1{font-size:23px}
.rf-welcome{align-items:flex-start;flex-direction:column;padding:20px}
.rf-stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
.rf-stat{padding:13px;gap:9px}
.rf-stat-icon{width:34px;height:34px}
.rf-stat strong{font-size:21px}
.rf-columns{grid-template-columns:1fr;gap:0}
.rf-profile-grid{grid-template-columns:1fr}
.rf-top-actions{gap:9px}
.rf-top-actions .btn{padding:8px}
}
@media(max-width:390px){.rf-stats{grid-template-columns:1fr}}
`;

export default function App() {
  const [lang, setLang] = useState("ar");
  const [page, setPage] = useState("home");
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(() => !!auth.getToken());
  const [notice, setNotice] = useState("");

  const t = T[lang];

  const go = (p) => {
    if (p === "signup") p = "login";
    setPage(p);
    if (p !== "login") setNotice("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setPage("login");
      setNotice(T[lang].sessionExpired);
    });
    return () => setUnauthorizedHandler(null);
  }, [lang]);

  useEffect(() => {
    if (!auth.getToken()) return;

    api("/auth/me")
      .then((me) => {
        auth.setSession(auth.getToken(), me);
        setUser(me);
        setPage("dashboard");
      })
      .catch(() => auth.clear())
      .finally(() => setBooting(false));
  }, []);

  const handleLogin = (loggedInUser) => {
    setUser(loggedInUser);
    setNotice("");
    setPage("dashboard");
    window.scrollTo(0, 0);
  };

  const logout = () => {
    auth.clear();
    setUser(null);
    setPage("login");
    window.scrollTo(0, 0);
  };

  const view = page === "dashboard" && !user ? "login" : page;

  return (
    <div className="app" dir={lang === "ar" ? "rtl" : "ltr"} lang={lang}>
      <style>{dashboardCSS}</style>

      {booting && <div className="auth"><p className="muted">{t.loading}</p></div>}

      {!booting && view === "home" && <>
        <Nav t={t} lang={lang} setLang={setLang} go={go} />
        <Home t={t} go={go} />
      </>}

      {!booting && view === "login" && (
        <Auth
          key={view}
          t={t}
          lang={lang}
          setLang={setLang}
          go={go}
          onLogin={handleLogin}
          notice={notice}
        />
      )}

      {!booting && view === "dashboard" && user && (
        <Dashboard
          t={t}
          lang={lang}
          setLang={setLang}
          user={user}
          go={go}
          onLogout={logout}
        />
      )}
    </div>
  );
}
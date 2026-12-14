import type { Resources } from "./en-ZA";

type Partial2<T> = { [K in keyof T]?: T[K] extends object ? Partial2<T[K]> : T[K] };

/** isiZulu. Missing strings fall back to English. Reviewed by the language unit before go-live. */
export const zuZA: Partial2<Resources> = {
  common: {
    appName: "AssessPro",
    tagline: "Ukuhlolwa nezivivinyo",
    loading: "Iyalayisha…",
    errorTitle: "Kukhona okungahambanga kahle",
    retry: "Zama futhi",
    signOut: "Phuma",
    language: "Ulimi",
    confirm: "Qinisekisa",
    cancel: "Khansela",
    save: "Londoloza",
    back: "Emuva",
    close: "Vala",
    offline: "Awuxhunyiwe ku-inthanethi. Sizophinde sixhume ngokuzenzakalela.",
    more: "Okunye",
  },
  student: {
    home: "Ekhaya",
    exams: "Izivivinyo",
    results: "Imiphumela",
    practice: "Ukuzijwayeza",
    support: "Usizo",
    greeting: "Sawubona, {{name}}",
    nextExam: "Isivivinyo sakho esilandelayo",
    noExams: "Awunazo izivivinyo ezihleliwe.",
    admission: "Letha ikhadi lakho lomfundi. Fika imizuzu engama-30 ngaphambi kokuqala.",
    noResults: "Ayikakhishwa imiphumela.",
    passed: "Uphumelele",
    notPassed: "Awuphumelelanga",
    appeal: "Buza noma udlulisele lo mphumela",
    appealSend: "Thumela isicelo",
    notifications: "Izaziso",
  },
};

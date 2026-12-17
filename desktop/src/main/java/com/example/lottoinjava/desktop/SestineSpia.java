package com.example.lottoinjava.desktop;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.TreeSet;

/**
 * SuperEnalotto - 4 sestine su una spia scelta dalla classifica dello scanner di spie.
 *
 * Usa gli stessi parametri dello scanner: periodo, colpi e combinazione (ambo, terno, quaterna).
 * La spia viene scelta dalla classifica dello scanner (posizione 1 = la prima). Per quella spia:
 *  1. si prendono i 12 numeri che piu' spesso escono nei colpi dopo la spia (stesso ordine dello scanner:
 *     cicli in cui compaiono, poi frequenza);
 *  2. fra le 924 sestine possibili di quel paniere si scelgono le 4 con piu' coppie uscite insieme nella stessa
 *     estrazione dopo la spia, con al massimo 3 numeri in comune fra due sestine;
 *  3. si verifica la tecnica in walk-forward (le sestine di ogni ciclo sono scelte solo con i cicli precedenti)
 *     contro la stessa tecnica senza spia e contro 4 sestine a caso, e su un secondo periodo.
 *
 * Classe senza dipendenze da JavaFX/Android: identica nella versione Linux e in quella Android.
 */
final class SestineSpia {

    private SestineSpia() { }

    static final int MIN_STORICO = 8;
    /** Cicli minimi della spia: come nello scanner. */
    static final int MIN_CICLI = MIN_STORICO + 15;
    static final int POOL = 12;
    static final int N_SESTINE = 4;
    private static final int RIPETIZIONI_CASO = 30;

    static final class Risultato {
        int spia, posizione, cicli, wfHit, wfProve, h2, n2, split, colpiRimasti = -1;
        boolean due, dividi, haBase;
        double wfPct, pBase, pCaso, zBase, zCaso, pct2, z2Base;
        final List<Integer> paniere = new ArrayList<>();
        final List<int[]> sestine = new ArrayList<>();
        String report;

        /** Tutti i numeri delle 4 sestine, senza doppioni e in ordine. */
        List<Integer> numeri() {
            TreeSet<Integer> t = new TreeSet<>();
            for (int[] s : sestine) for (int x : s) t.add(x);
            return new ArrayList<>(t);
        }
    }

    // ------------------------------------------------------------------ statistiche dei cicli

    private static final class Stat {
        final int[] cicli = new int[91], freq = new int[91];
        final int[][] co = new int[91][91];
    }

    private static final class Esito {
        int cicli, wfHit, wfProve, h2, n2;
        boolean due;
        final List<Integer> paniere = new ArrayList<>();
        final List<int[]> sestine = new ArrayList<>();
    }

    private static void accumula(int[][] num, int i, int colpi, Stat s) {
        int[] cnt = new int[91];
        for (int j = i + 1; j <= i + colpi; j++) {
            int[] d = num[j];
            for (int a = 0; a < d.length; a++) {
                cnt[d[a]]++;
                for (int b = a + 1; b < d.length; b++) s.co[Math.min(d[a], d[b])][Math.max(d[a], d[b])]++;
            }
        }
        for (int x = 1; x <= 90; x++) if (cnt[x] > 0) { s.cicli[x]++; s.freq[x] += cnt[x]; }
    }

    /** Paniere: i POOL numeri col piu' alto numero di cicli, poi frequenza (stesso ordine dello scanner). */
    private static List<Integer> paniere(Stat s, boolean[] escludi) {
        List<Integer> c = new ArrayList<>();
        for (int x = 1; x <= 90; x++) if (!escludi[x]) c.add(x);
        Collections.sort(c, (a, b) -> {
            int r = Integer.compare(s.cicli[b], s.cicli[a]);
            if (r != 0) return r;
            r = Integer.compare(s.freq[b], s.freq[a]);
            return r != 0 ? r : Integer.compare(a, b);
        });
        return new ArrayList<>(c.subList(0, Math.min(POOL, c.size())));
    }

    private static final Map<Integer, int[][]> CACHE_COMBI = new HashMap<>();

    /** Tutte le combinazioni di 6 indici su n, in ordine lessicografico (le prime sono quelle dei numeri meglio classificati). */
    private static synchronized int[][] combinazioni(int n) {
        int[][] c = CACHE_COMBI.get(n);
        if (c != null) return c;
        List<int[]> l = new ArrayList<>();
        int[] cur = new int[6];
        gen(n, 0, 0, cur, l);
        c = l.toArray(new int[0][]);
        CACHE_COMBI.put(n, c);
        return c;
    }

    private static void gen(int n, int da, int pos, int[] cur, List<int[]> out) {
        if (pos == 6) { out.add(cur.clone()); return; }
        for (int i = da; i <= n - (6 - pos); i++) { cur[pos] = i; gen(n, i + 1, pos + 1, cur, out); }
    }

    /** Sceglie le N_SESTINE sestine del paniere: piu' coppie uscite insieme, al massimo 3 numeri in comune fra due sestine. */
    private static List<int[]> scegli(Stat s, List<Integer> pool) {
        List<int[]> out = new ArrayList<>();
        int m = pool.size();
        if (m < 6) return out;
        int[][] comb = combinazioni(m);
        int[][] pp = new int[m][m];
        int[] cc = new int[m];
        for (int i = 0; i < m; i++) {
            cc[i] = s.cicli[pool.get(i)];
            for (int j = i + 1; j < m; j++) {
                int a = pool.get(i), b = pool.get(j);
                pp[i][j] = s.co[Math.min(a, b)][Math.max(a, b)];
            }
        }
        int nc = comb.length;
        long[] punti = new long[nc], somC = new long[nc];
        int[] mask = new int[nc];
        for (int c = 0; c < nc; c++) {
            int[] ix = comb[c];
            long p = 0, sc = 0;
            int mk = 0;
            for (int a = 0; a < 6; a++) {
                sc += cc[ix[a]];
                mk |= 1 << ix[a];
                for (int b = a + 1; b < 6; b++) p += pp[ix[a]][ix[b]];
            }
            punti[c] = p; somC[c] = sc; mask[c] = mk;
        }
        boolean[] usata = new boolean[nc];
        List<Integer> scelte = new ArrayList<>();
        for (int maxCom = 3; maxCom <= 5 && scelte.size() < N_SESTINE; maxCom++) {
            while (scelte.size() < N_SESTINE) {
                int best = -1;
                for (int c = 0; c < nc; c++) {
                    if (usata[c]) continue;
                    boolean ok = true;
                    for (int q : scelte) if (Integer.bitCount(mask[c] & mask[q]) > maxCom) { ok = false; break; }
                    if (!ok) continue;
                    if (best < 0 || punti[c] > punti[best] || (punti[c] == punti[best] && somC[c] > somC[best])) best = c;
                }
                if (best < 0) break;
                scelte.add(best);
                usata[best] = true;
            }
        }
        for (int c : scelte) {
            int[] r = new int[6];
            for (int a = 0; a < 6; a++) r[a] = pool.get(comb[c][a]);
            java.util.Arrays.sort(r);
            out.add(r);
        }
        return out;
    }

    private static boolean[][] maschere(List<int[]> ses) {
        boolean[][] g = new boolean[ses.size()][91];
        for (int i = 0; i < ses.size(); i++) for (int x : ses.get(i)) g[i][x] = true;
        return g;
    }

    /** Successo del ciclo: in uno dei colpi almeno "tipo" numeri di una stessa sestina sono nella stessa estrazione. */
    private static boolean successo(int[][] num, int i, int colpi, boolean[][] g, int tipo) {
        for (int j = i + 1; j <= i + colpi; j++) {
            for (boolean[] s : g) {
                int m = 0;
                for (int x : num[j]) if (s[x]) m++;
                if (m >= tipo) return true;
            }
        }
        return false;
    }

    private static Esito valuta(int[][] num, int[] anno, List<Integer> ev, boolean[] escludi, int colpi, int tipo,
                                int split, boolean dividi) {
        Esito r = new Esito();
        r.cicli = ev.size();
        Stat st = new Stat();
        for (int q = 0; q < ev.size(); q++) {
            int i = ev.get(q);
            if (q >= MIN_STORICO) {
                r.wfProve++;
                if (successo(num, i, colpi, maschere(scegli(st, paniere(st, escludi))), tipo)) r.wfHit++;
            }
            accumula(num, i, colpi, st);
        }
        r.paniere.addAll(paniere(st, escludi));
        r.sestine.addAll(scegli(st, r.paniere));
        if (dividi) {
            Stat s2 = new Stat();
            int nTrain = 0;
            List<Integer> test = new ArrayList<>();
            for (int i : ev) {
                if (anno[i + colpi] < split) { accumula(num, i, colpi, s2); nTrain++; }
                else if (anno[i] >= split) test.add(i);
            }
            if (nTrain >= MIN_STORICO && !test.isEmpty()) {
                boolean[][] g2 = maschere(scegli(s2, paniere(s2, escludi)));
                for (int i : test) { r.n2++; if (successo(num, i, colpi, g2, tipo)) r.h2++; }
                r.due = r.n2 > 0;
            }
        }
        return r;
    }

    private static double zScore(int hit, int prove, double p) {
        if (prove <= 0 || p <= 0 || p >= 1) return 0;
        return (hit - prove * p) / Math.sqrt(prove * p * (1 - p));
    }

    /** Successo medio di 4 sestine a caso sugli stessi cicli di prova (seme fisso: risultato ripetibile). */
    private static double probCaso(int[][] num, List<Integer> prove, int colpi, int tipo, long seme) {
        if (prove.isEmpty()) return 0;
        Random rnd = new Random(seme);
        int[] mazzo = new int[90];
        long hit = 0, tot = 0;
        for (int rep = 0; rep < RIPETIZIONI_CASO; rep++) {
            for (int i : prove) {
                boolean[][] g = new boolean[N_SESTINE][91];
                for (int s = 0; s < N_SESTINE; s++) {
                    for (int x = 0; x < 90; x++) mazzo[x] = x + 1;
                    for (int a = 0; a < 6; a++) {
                        int p = a + rnd.nextInt(90 - a);
                        int t = mazzo[a]; mazzo[a] = mazzo[p]; mazzo[p] = t;
                        g[s][mazzo[a]] = true;
                    }
                }
                tot++;
                if (successo(num, i, colpi, g, tipo)) hit++;
            }
        }
        return hit / (double) tot;
    }

    // ------------------------------------------------------------------ calcolo

    /**
     * @param date      date delle estrazioni del periodo, in ordine crescente
     * @param num       i 6 numeri di ogni estrazione (stesso ordine di date)
     * @param spia      la spia scelta (1-90)
     * @param posizione posizione della spia nella classifica dello scanner, 0 se scelta a mano (solo per il rapporto)
     * @param colpi     colpi dopo la spia (1-50)
     * @param tipo      2 = ambo, 3 = terno, 4 = quaterna (numeri di una stessa sestina nella stessa estrazione)
     * @param testaScan riga di descrizione della spia nella classifica dello scanner (puo' essere vuota)
     */
    static Risultato calcola(LocalDate[] date, int[][] num, int spia, int posizione, int colpi, int tipo, String testaScan) {
        final int n = date.length;
        if (n == 0) throw new IllegalArgumentException("Nessuna estrazione nel periodo selezionato.");
        if (colpi < 1 || colpi > 50) throw new IllegalArgumentException("I colpi devono essere tra 1 e 50.");
        if (tipo < 2 || tipo > 4) throw new IllegalArgumentException("La combinazione deve essere ambo, terno o quaterna.");
        if (spia < 1 || spia > 90) throw new IllegalArgumentException("La spia deve essere tra 1 e 90.");
        if (n < colpi + MIN_CICLI) throw new IllegalArgumentException("Servono almeno " + (colpi + MIN_CICLI) + " estrazioni nel periodo.");
        final int[] anno = new int[n];
        for (int i = 0; i < n; i++) anno[i] = date[i].getYear();
        int y0 = anno[0], y1 = anno[n - 1];
        int split = (int) Math.round(y0 + (y1 - y0 + 1) * 0.7);
        boolean dividi = split > y0 && split <= y1;

        Risultato res = new Risultato();
        res.spia = spia; res.posizione = posizione; res.split = split; res.dividi = dividi;

        // base: stessa tecnica senza spia (le sestine si scelgono dopo ogni estrazione)
        List<Integer> tutti = new ArrayList<>();
        for (int i = 0; i + colpi < n; i++) tutti.add(i);
        Esito base = valuta(num, anno, tutti, new boolean[91], colpi, tipo, split, dividi);
        res.haBase = base.wfProve > 0;

        // cicli della spia
        List<Integer> ev = new ArrayList<>();
        int aperto = -1;
        for (int i = 0; i < n; i++) {
            boolean ha = false;
            for (int x : num[i]) if (x == spia) { ha = true; break; }
            if (!ha) continue;
            if (i + colpi < n) ev.add(i); else aperto = i;
        }
        if (ev.size() < MIN_CICLI)
            throw new IllegalArgumentException("La spia " + spia + " ha solo " + ev.size() + " cicli completi nel periodo (ne servono almeno "
                    + MIN_CICLI + "): allarga il periodo o riduci i colpi.");
        boolean[] escludi = new boolean[91];
        escludi[spia] = true;
        Esito e = valuta(num, anno, ev, escludi, colpi, tipo, split, dividi);

        res.cicli = e.cicli; res.wfHit = e.wfHit; res.wfProve = e.wfProve;
        res.wfPct = e.wfProve > 0 ? e.wfHit * 100.0 / e.wfProve : 0;
        res.pCaso = probCaso(num, ev.subList(MIN_STORICO, ev.size()), colpi, tipo, 20260101L + spia);
        res.pBase = res.haBase ? base.wfHit / (double) base.wfProve : res.pCaso;
        res.zBase = zScore(e.wfHit, e.wfProve, res.pBase);
        res.zCaso = zScore(e.wfHit, e.wfProve, res.pCaso);
        res.due = e.due; res.h2 = e.h2; res.n2 = e.n2;
        if (e.due) {
            double pB2 = base.due ? base.h2 / (double) base.n2 : res.pBase;
            res.pct2 = e.h2 * 100.0 / e.n2;
            res.z2Base = zScore(e.h2, e.n2, pB2);
        }
        res.paniere.addAll(e.paniere);
        res.sestine.addAll(e.sestine);
        if (aperto >= 0) res.colpiRimasti = colpi - (n - 1 - aperto);
        res.report = rapporto(res, date, num, aperto, colpi, tipo, testaScan);
        return res;
    }

    private static String num2(int x) { return String.format(Locale.ROOT, "%02d", x); }

    private static String elenco(int[] v) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < v.length; i++) sb.append(i > 0 ? " " : "").append(num2(v[i]));
        return sb.toString();
    }

    private static String rapporto(Risultato r, LocalDate[] date, int[][] num, int aperto, int colpi, int tipo, String testaScan) {
        final String linea = "============================================================================";
        final String tratti = "----------------------------------------------------------------------------";
        String t = tipo == 2 ? "ambo" : (tipo == 3 ? "terno" : "quaterna");
        int n = date.length;
        StringBuilder sb = new StringBuilder();
        sb.append("* 4 SESTINE SULLA SPIA DELLO SCANNER - SUPERENALOTTO\n").append(linea).append("\n");
        sb.append("Periodo: ").append(date[0]).append(" - ").append(date[n - 1]).append(" (").append(n).append(" estrazioni) - ")
                .append(colpi).append(" colpi - sorte: ").append(t).append(" (almeno ").append(tipo)
                .append(" numeri della stessa sestina nella stessa estrazione)\n");
        sb.append("Spia scelta: ").append(num2(r.spia));
        if (r.posizione > 0) sb.append(" (posizione ").append(r.posizione).append(" nella classifica dello scanner");
        else sb.append(" (scelta da te");
        if (testaScan != null && !testaScan.isEmpty()) sb.append(": ").append(testaScan);
        sb.append(")\n");
        sb.append("Cicli completi della spia: ").append(r.cicli);
        if (r.colpiRimasti >= 0) sb.append(" - spia ATTIVA: ancora ").append(r.colpiRimasti).append(" colpi");
        sb.append("\n\n");

        sb.append("PANIERE DI ").append(r.paniere.size()).append(" NUMERI (quelli che piu' spesso seguono la spia: cicli, poi frequenza)\n").append(tratti).append("\n");
        for (int i = 0; i < r.paniere.size(); i++) sb.append(i > 0 ? " - " : "").append(num2(r.paniere.get(i)));
        sb.append("\n\n");

        sb.append("LE ").append(r.sestine.size()).append(" SESTINE DA GIOCARE (al massimo 3 numeri in comune fra due sestine)\n").append(tratti).append("\n");
        for (int i = 0; i < r.sestine.size(); i++) sb.append(String.format(Locale.ROOT, "%d. %s%n", i + 1, elenco(r.sestine.get(i))));
        sb.append("Numeri coinvolti: ").append(r.numeri().size()).append("\n");

        if (aperto >= 0 && !r.sestine.isEmpty()) {
            sb.append("\nCICLO IN CORSO (spia uscita il ").append(date[aperto]).append(")\n").append(tratti).append("\n");
            if (aperto == n - 1) sb.append("La spia e' appena uscita: nessun colpo ancora estratto.\n");
            for (int j = aperto + 1; j < n; j++) {
                sb.append("colpo ").append(j - aperto).append(" (").append(date[j]).append("): ");
                StringBuilder dett = new StringBuilder();
                int best = 0;
                for (int s = 0; s < r.sestine.size(); s++) {
                    int m = 0;
                    for (int x : num[j]) for (int y : r.sestine.get(s)) if (x == y) m++;
                    best = Math.max(best, m);
                    dett.append(s > 0 ? " " : "").append(m);
                }
                sb.append("numeri presi per sestina ").append(dett).append(best >= tipo ? "  <-- " + t.toUpperCase(Locale.ROOT) + "!" : "").append("\n");
            }
        }

        sb.append("\nVERIFICA WALK-FORWARD (le sestine di ogni ciclo sono scelte solo con i cicli precedenti)\n").append(tratti).append("\n");
        sb.append(String.format(Locale.ROOT, "Con la spia %02d:           %d su %d cicli = %.1f%%%n", r.spia, r.wfHit, r.wfProve, r.wfPct));
        if (r.haBase) sb.append(String.format(Locale.ROOT, "Senza spia (base):         %.1f%%  (stessa tecnica dopo ogni estrazione)%n", r.pBase * 100));
        sb.append(String.format(Locale.ROOT, "4 sestine a caso:          %.1f%%  (stessi cicli, %d ripetizioni)%n", r.pCaso * 100, RIPETIZIONI_CASO));
        sb.append(String.format(Locale.ROOT, "Scarto z dalla base:       %+.2f%n", r.zBase));
        sb.append(String.format(Locale.ROOT, "Scarto z dal puro caso:    %+.2f%n", r.zCaso));
        if (r.dividi) {
            if (r.due) sb.append(String.format(Locale.ROOT, "Secondo periodo (dal %d): %d su %d = %.1f%%, scarto z dalla base %+.2f%n", r.split, r.h2, r.n2, r.pct2, r.z2Base));
            else sb.append("Secondo periodo: cicli insufficienti per un controllo.\n");
        }

        sb.append("\nLETTURA ONESTA\n").append(tratti).append("\n");
        sb.append("La spia e' stata scelta perche' in testa alla classifica sugli stessi dati: il valore e' ottimista (la scelta cade\n")
                .append("su una spia fra 90, qualcuna in alto c'e' anche per pura fortuna). Conta soprattutto il secondo periodo.\n");
        if (r.haBase) sb.append(String.format(Locale.ROOT, "Senza spia lo stesso metodo riesce %.1f%%, 4 sestine a caso %.1f%%: la differenza fra questi due valori non dipende dalla spia\n(le sestine del paniere condividono numeri e coprono meno numeri di 4 sestine a caso: con l'ambo questo penalizza, con terno e quaterna aiuta).\n", r.pBase * 100, r.pCaso * 100));
        sb.append("Nel SuperEnalotto ogni estrazione e' indipendente: nessuna spia e nessuna sestina cambia la probabilita' reale dell'estrazione successiva.\n");
        return sb.toString();
    }
}

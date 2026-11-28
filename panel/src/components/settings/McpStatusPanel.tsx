'use client';

import { useCallback, useEffect, useState } from 'react';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Chip from '@mui/material/Chip';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Divider from '@mui/material/Divider';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import CircularProgress from '@mui/material/CircularProgress';
import RefreshIcon from '@mui/icons-material/Refresh';
import { apiClient } from '@/lib/api';
import type { McpState, McpStatus } from '@/types';

const STATE_INFO: Record<McpState, { label: string; color: 'success' | 'warning' | 'default' | 'error'; hint: string }> = {
  aktif: { label: 'Bagli', color: 'success', hint: 'YAPO son 24 saat icinde termostata baglandi.' },
  bosta: { label: 'Bosta', color: 'warning', hint: 'Anahtar gecerli ama YAPO 24 saattir baglanmadi.' },
  kullanilmadi: { label: 'Hic baglanmadi', color: 'default', hint: 'Anahtar olusturulmus, henuz kullanilmamis.' },
  anahtar_yok: { label: 'Anahtar yok', color: 'error', hint: 'Gecerli MCP anahtari yok; YAPO baglanamaz.' },
};

const TOOL_LABELS: Record<string, string> = {
  termostat_durum: 'Durum okuma',
  oda_gecmisi: 'Oda gecmisi',
  hava_tahmini: 'Hava tahmini',
  enerji_ozeti: 'Enerji ozeti',
  termal_analiz: 'Termal analiz',
  hedef_derece_ayarla: 'Hedef derece',
  mod_ayarla: 'Mod degisikligi',
  boost_baslat: 'Boost baslat',
  boost_iptal: 'Boost iptal',
};

function fmt(ts: string | null | undefined): string {
  if (!ts) return '—';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function ago(ts: string | null | undefined): string {
  if (!ts) return 'hic';
  const s = Math.max(0, (Date.now() - new Date(ts).getTime()) / 1000);
  if (s < 90) return 'az once';
  if (s < 3600) return `${Math.round(s / 60)} dk once`;
  if (s < 86400) return `${Math.round(s / 3600)} saat once`;
  return `${Math.round(s / 86400)} gun once`;
}

function argText(args: Record<string, unknown>): string {
  const e = Object.entries(args);
  if (e.length === 0) return '—';
  return e.map(([k, v]) => `${k}=${String(v)}`).join(', ');
}

/** Ayarlar > YAPO / MCP Baglantisi icerigi. Yalniz admin icin render edilir. */
export default function McpStatusPanel() {
  const [data, setData] = useState<McpStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiClient.getMcpStatus());
    } catch {
      setError('MCP durumu alinamadi.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 60_000);
    return () => clearInterval(t);
  }, [load]);

  if (!data) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 3 }}>
        {error ? <Alert severity="error" sx={{ width: '100%' }}>{error}</Alert> : <CircularProgress size={28} />}
      </Box>
    );
  }

  const info = STATE_INFO[data.state] ?? STATE_INFO.anahtar_yok;
  const usedTools = data.tools.filter((t) => t.calls > 0);
  const totalErr = data.tools.reduce((a, t) => a + t.errors, 0);

  return (
    <Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap', mb: 1 }}>
        <Chip label={info.label} color={info.color} size="small" />
        <Typography variant="body2" color="text.secondary">
          Son baglanti: {fmt(data.last_used_at)} ({ago(data.last_used_at)})
        </Typography>
        <Box sx={{ flexGrow: 1 }} />
        <Button size="small" startIcon={loading ? <CircularProgress size={14} /> : <RefreshIcon />} onClick={load} disabled={loading}>
          Yenile
        </Button>
      </Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {info.hint} Uc nokta <code>{data.endpoint}</code> · sunucu {data.server.name} v{data.server.version} ·
        yazma siniri {data.limits.write_limit}/{Math.round(data.limits.write_window_s / 60)} dk ·
        hedef {data.limits.min_target}–{data.limits.max_target}°C
      </Typography>

      {error && <Alert severity="warning" sx={{ mb: 2 }}>{error} Gosterilen veri eski olabilir.</Alert>}
      {data.auth_fails > 0 && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Reddedilen baglanti denemesi: {data.auth_fails} (son: {fmt(data.last_auth_fail_at)}). Gecersiz veya iptal edilmis
          anahtar kullaniliyor olabilir.
        </Alert>
      )}

      <Typography variant="subtitle2" sx={{ mb: 1 }}>Anahtarlar</Typography>
      <TableContainer sx={{ mb: 2 }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Ad</TableCell>
              <TableCell>Hesap</TableCell>
              <TableCell>Olusturma</TableCell>
              <TableCell>Son kullanim</TableCell>
              <TableCell>Durum</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {data.keys.length === 0 && (
              <TableRow><TableCell colSpan={5}>Anahtar yok.</TableCell></TableRow>
            )}
            {data.keys.map((k) => (
              <TableRow key={k.name + (k.created_at ?? '')}>
                <TableCell>{k.name}</TableCell>
                <TableCell>{k.user_email ?? '—'}</TableCell>
                <TableCell>{fmt(k.created_at)}</TableCell>
                <TableCell>{fmt(k.last_used_at)}</TableCell>
                <TableCell>
                  {k.revoked
                    ? <Chip label="Iptal" size="small" variant="outlined" />
                    : <Chip label="Gecerli" size="small" color="success" variant="outlined" />}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" sx={{ mb: 0.5 }}>Arac kullanimi</Typography>
      <Typography variant="caption" color="text.secondary" component="p" sx={{ mb: 1 }}>
        {fmt(data.stats_since)} tarihinden (API son baslangic) beri · toplam hata {totalErr}
      </Typography>
      {usedTools.length === 0 ? (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>Bu sure icinde arac cagrisi yok.</Typography>
      ) : (
        <TableContainer sx={{ mb: 2 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Arac</TableCell>
                <TableCell align="right">Cagri</TableCell>
                <TableCell align="right">Hata</TableCell>
                <TableCell>Son</TableCell>
                <TableCell>Son hata</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {usedTools.map((t) => (
                <TableRow key={t.name}>
                  <TableCell>
                    {TOOL_LABELS[t.name] ?? t.name}
                    {t.write && <Chip label="yazma" size="small" variant="outlined" sx={{ ml: 1 }} />}
                  </TableCell>
                  <TableCell align="right">{t.calls}</TableCell>
                  <TableCell align="right">{t.errors}</TableCell>
                  <TableCell>{fmt(t.last_at)}</TableCell>
                  <TableCell>{t.last_error ?? '—'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" sx={{ mb: 1 }}>Son sesli degisiklikler</Typography>
      {data.recent_writes.length === 0 ? (
        <Typography variant="body2" color="text.secondary">YAPO henuz bir degisiklik yapmadi.</Typography>
      ) : (
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Zaman</TableCell>
                <TableCell>Islem</TableCell>
                <TableCell>Deger</TableCell>
                <TableCell>Isteyen</TableCell>
                <TableCell>Sonuc</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.recent_writes.map((w, i) => (
                <TableRow key={`${w.at}-${i}`}>
                  <TableCell>{fmt(w.at)}</TableCell>
                  <TableCell>{TOOL_LABELS[w.tool] ?? w.tool}</TableCell>
                  <TableCell>{argText(w.args)}</TableCell>
                  <TableCell>{w.istek_sahibi ?? '—'}</TableCell>
                  <TableCell>
                    <Chip
                      size="small"
                      variant="outlined"
                      label={w.sonuc ?? '—'}
                      color={w.sonuc === 'tamam' ? 'success' : 'error'}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  );
}

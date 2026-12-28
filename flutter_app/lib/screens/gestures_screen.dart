import 'dart:async';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../services/api_client.dart';
import '../theme/crimson_theme.dart';

class _ActionOption {
  const _ActionOption(this.id, this.label, this.hint);
  final String id;
  final String label;
  final String hint;
}

const _actionOptions = <_ActionOption>[
  _ActionOption('play_media', '🎵 MP3 / MP4 Oynat', 'Dosya yolu seçin (ör. C:\\sesler\\giris.mp3)'),
  _ActionOption('hotkey', '⌨️ Klavye Kısayolu (OBS vb.)', 'Örn: ctrl+shift+m, f9, media_next, enter'),
  _ActionOption('volume_dial', '🔊 BMW Ses Kontrolü', 'Adım yüzdesi (ör. 4)'),
  _ActionOption('mute_toggle', '🔇 Sesi Kapat / Aç (Mute)', 'Ek değer gerekmez'),
  _ActionOption('command', '⚡ Komut / Uygulama Çalıştır', 'Örn: notepad veya özel script'),
  _ActionOption('none', '⛔ Kapalı (Aksiyon Yok)', 'Devre dışı'),
];

class _PresetOption {
  const _PresetOption(this.value, this.label);
  final String value;
  final String label;
}

const _hotkeyPresets = <_PresetOption>[
  _PresetOption('media_play_pause', '⏯️ Şarkıyı Oynat / Duraklat'),
  _PresetOption('media_next', '⏭️ Sonraki Şarkı'),
  _PresetOption('media_prev', '⏮️ Önceki Şarkı'),
  _PresetOption('media_stop', '⏹️ Medyayı Durdur'),
  _PresetOption('volume_mute', '🔇 Sesi Kapat / Aç (Mute)'),
  _PresetOption('volume_up', '🔊 Sesi Artır'),
  _PresetOption('volume_down', '🔉 Sesi Kıs'),
  _PresetOption('ctrl+shift+m', '🎙️ OBS Mikrofon / Kamera (Ctrl+Shift+M)'),
  _PresetOption('f9', '📹 OBS Kayıt / Sahne (F9)'),
  _PresetOption('enter', '✅ Onayla (Enter)'),
  _PresetOption('esc', '❌ Reddet / İptal (Esc)'),
  _PresetOption('alt+tab', '🔄 Pencere Değiştir (Alt+Tab)'),
  _PresetOption('win+d', '🖥️ Masaüstünü Göster (Win+D)'),
  _PresetOption('win+shift+s', '📸 Ekran Alıntısı (Win+Shift+S)'),
  _PresetOption('__custom__', '✏️ Özel Kısayol Yaz...'),
];

const _volumeStepPresets = <_PresetOption>[
  _PresetOption('2', '🐢 Hassas (%2)'),
  _PresetOption('4', '⚖️ Normal (%4)'),
  _PresetOption('8', '⚡ Hızlı (%8)'),
];

class _GestureVisual {
  const _GestureVisual(this.emoji, this.accent);
  final String emoji;
  final Color accent;
}

const _gestureVisuals = <String, _GestureVisual>{
  'OPEN_TO_FIST': _GestureVisual('✋✊', CrimsonColors.crimson),
  'TWO_HANDS_OPEN': _GestureVisual('🙌', CrimsonColors.cyan),
  'PALM_SWIPE_RIGHT': _GestureVisual('🤚➡️', CrimsonColors.cyan),
  'PALM_SWIPE_LEFT': _GestureVisual('⬅️🤚', CrimsonColors.flame),
  'VOLUME_DIAL': _GestureVisual('☝️🔄', CrimsonColors.acid),
  'THUMBS_UP': _GestureVisual('👍', CrimsonColors.acid),
  'THUMBS_DOWN': _GestureVisual('👎', CrimsonColors.crimson),
};

class GesturesScreen extends StatefulWidget {
  const GesturesScreen({super.key, required this.api});
  final RivenApiClient api;

  @override
  State<GesturesScreen> createState() => _GesturesScreenState();
}

class _GesturesScreenState extends State<GesturesScreen> {
  bool _loading = true;
  bool _saving = false;
  bool _toggling = false;
  bool _running = false;
  double _fps = 0.0;
  String? _error;

  List<Map<String, dynamic>> _cameras = const [];
  int _selectedCameraIndex = 4;
  String _selectedCameraName = 'Camera (NVIDIA Broadcast)';

  List<Map<String, dynamic>> _items = [];
  List<Map<String, dynamic>> _recentEvents = const [];
  List<Map<String, dynamic>> _detectedHands = const [];
  final Map<String, TextEditingController> _targetCtrls = {};
  Timer? _statusTimer;

  @override
  void initState() {
    super.initState();
    unawaited(_loadAll());
    _statusTimer = Timer.periodic(const Duration(milliseconds: 1200), (_) {
      if (mounted) unawaited(_refreshStatusOnly());
    });
  }

  @override
  void dispose() {
    _statusTimer?.cancel();
    for (final c in _targetCtrls.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.getGestureCameras(),
        widget.api.getGestureMappings(),
        widget.api.getGestureStatus(),
      ]);
      final cams = results[0] as List<Map<String, dynamic>>;
      final mapData = results[1] as Map<String, dynamic>;
      final st = results[2] as Map<String, dynamic>;

      final rawItems = (mapData['items'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();

      for (final item in rawItems) {
        final id = item['id']?.toString() ?? '';
        final target = item['target']?.toString() ?? '';
        _targetCtrls.putIfAbsent(id, () => TextEditingController(text: target));
        _targetCtrls[id]!.text = target;
      }

      if (!mounted) return;
      setState(() {
        _cameras = cams;
        _items = rawItems;
        _selectedCameraIndex = (mapData['camera_index'] as num?)?.toInt() ?? 4;
        _selectedCameraName = mapData['camera_name']?.toString() ?? 'Camera (NVIDIA Broadcast)';
        _applyStatus(st);
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = 'El kontrolü verileri alınamadı: $e';
        _loading = false;
      });
    }
  }

  Future<void> _refreshStatusOnly() async {
    try {
      final st = await widget.api.getGestureStatus();
      if (!mounted) return;
      setState(() => _applyStatus(st));
    } catch (_) {}
  }

  void _applyStatus(Map<String, dynamic> st) {
    _running = st['running'] == true;
    _fps = (st['fps'] as num?)?.toDouble() ?? 0.0;
    final dh = st['detected_hands'];
    if (dh is List) {
      _detectedHands = dh
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    } else {
      _detectedHands = const [];
    }
    final evs = st['recent_events'];
    if (evs is List) {
      _recentEvents = evs
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList();
    }
  }

  Future<void> _saveMappings() async {
    setState(() => _saving = true);
    try {
      final payload = <String, Map<String, dynamic>>{};
      for (final item in _items) {
        final id = item['id']?.toString() ?? '';
        payload[id] = {
          'enabled': item['enabled'] == true,
          'action_type': item['action_type']?.toString() ?? 'none',
          'target': _targetCtrls[id]?.text.trim() ?? '',
          'label': item['label']?.toString() ?? '',
        };
      }
      await widget.api.updateGestureMappings(
        mappings: payload,
        cameraIndex: _selectedCameraIndex,
        cameraName: _selectedCameraName,
      );
      _snack('El hareketi eşleştirmeleri kaydedildi.', CrimsonColors.acid);
    } catch (e) {
      _snack('Kaydetme hatası: $e', CrimsonColors.crimson);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _toggleRunning() async {
    setState(() => _toggling = true);
    try {
      final st = _running
          ? await widget.api.stopGestures()
          : await widget.api.startGestures(
              cameraIndex: _selectedCameraIndex,
              cameraName: _selectedCameraName,
            );
      if (!mounted) return;
      setState(() => _applyStatus(st));
      _snack(
        _running ? 'El takibi başlatıldı ($_selectedCameraName).' : 'El takibi durduruldu.',
        _running ? CrimsonColors.acid : CrimsonColors.cyan,
      );
    } catch (e) {
      _snack('Kamera başlatma/durdurma hatası: $e', CrimsonColors.crimson);
    } finally {
      if (mounted) setState(() => _toggling = false);
    }
  }

  Future<void> _pickMediaFile(String gestureId) async {
    final result = await FilePicker.platform.pickFiles(
      dialogTitle: 'MP3 veya MP4 Dosyası Seç',
      type: FileType.custom,
      allowedExtensions: ['mp3', 'wav', 'm4a', 'mp4', 'mkv', 'webm'],
    );
    final path = result?.files.single.path;
    if (path != null && path.isNotEmpty) {
      setState(() {
        _targetCtrls[gestureId]?.text = path;
      });
    }
  }

  Future<void> _testGesture(String gestureId) async {
    await _saveMappings();
    try {
      final res = await widget.api.testGesture(gestureId);
      await _refreshStatusOnly();
      final ok = res['ok'] == true;
      final detail = res['detail']?.toString() ?? 'Tamamlandı';
      _snack(detail, ok ? CrimsonColors.acid : CrimsonColors.crimson);
    } catch (e) {
      _snack('Test hatası: $e', CrimsonColors.crimson);
    }
  }

  void _snack(String msg, Color accent) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(msg, style: const TextStyle(color: CrimsonColors.textPrimary)),
        backgroundColor: CrimsonColors.surface2,
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(color: accent.withValues(alpha: 0.7)),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(
        child: CircularProgressIndicator(color: CrimsonColors.crimson),
      );
    }

    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (_error != null)
            Container(
              width: double.infinity,
              margin: const EdgeInsets.only(bottom: 16),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: CrimsonColors.crimsonDim,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: CrimsonColors.crimson),
              ),
              child: Text(_error!, style: CrimsonTextStyles.body),
            ),

          // 1) Üst Kamera & Durum Kontrol Paneli
          _buildTopControlCard(),
          const SizedBox(height: 18),

          // 2) Jest -> Aksiyon Eşleştirme Tablosu
          Row(
            children: [
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('EL HAREKETİ EŞLEŞTİRME TABLOSU', style: CrimsonTextStyles.eyebrow),
                    SizedBox(height: 4),
                    Text(
                      'Her hareket için MP3/MP4 dosyası, OBS kısayolu veya sistem aksiyonu seç.',
                      style: CrimsonTextStyles.muted,
                    ),
                  ],
                ),
              ),
              FilledButton.icon(
                onPressed: _saving ? null : _saveMappings,
                style: FilledButton.styleFrom(
                  backgroundColor: CrimsonColors.crimson,
                  foregroundColor: CrimsonColors.textPrimary,
                ),
                icon: const Icon(Icons.save_outlined, size: 18),
                label: Text(_saving ? 'Kaydediliyor...' : 'Kaydet'),
              ),
            ],
          ),
          const SizedBox(height: 12),

          ..._items.map(_buildGestureRow),
          const SizedBox(height: 20),

          // 3) Son Tetiklenen Olaylar
          _buildRecentEventsCard(),
        ],
      ),
    );
  }

  Widget _buildTopControlCard() {
    final camDropdownItems = _cameras.map((c) {
      final idx = (c['index'] as num).toInt();
      final name = c['name']?.toString() ?? 'Kamera $idx';
      return DropdownMenuItem<int>(
        value: idx,
        child: Text('[$idx] $name', overflow: TextOverflow.ellipsis),
      );
    }).toList();

    final hasSelected = camDropdownItems.any((e) => e.value == _selectedCameraIndex);
    if (!hasSelected) {
      camDropdownItems.add(
        DropdownMenuItem<int>(
          value: _selectedCameraIndex,
          child: Text('[$_selectedCameraIndex] $_selectedCameraName'),
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: CrimsonColors.surface1,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: CrimsonColors.border),
      ),
      child: Wrap(
        spacing: 14,
        runSpacing: 12,
        crossAxisAlignment: WrapCrossAlignment.center,
        alignment: WrapAlignment.spaceBetween,
        children: [
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 10,
                height: 10,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: _running ? CrimsonColors.acid : CrimsonColors.textMuted,
                ),
              ),
              const SizedBox(width: 10),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    _running ? 'EL TAKİBİ AKTİF (${_fps.toStringAsFixed(1)} FPS)' : 'EL TAKİBİ KAPALI',
                    style: CrimsonTextStyles.sectionTitle.copyWith(
                      color: _running ? CrimsonColors.acid : CrimsonColors.textPrimary,
                    ),
                  ),
                  Text(
                    _running
                        ? (_detectedHands.isEmpty
                            ? '$_selectedCameraName • El bekleniyor...'
                            : '$_selectedCameraName • ${_detectedHands.map((h) => '${h['hand']}: ${h['pose']} (${h['open_fingers']}/5)').join(' | ')}')
                        : _selectedCameraName,
                    style: CrimsonTextStyles.muted.copyWith(
                      color: _detectedHands.isNotEmpty ? CrimsonColors.cyan : null,
                    ),
                  ),
                ],
              ),
            ],
          ),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              SizedBox(
                width: 280,
                child: DropdownButtonFormField<int>(
                  initialValue: _selectedCameraIndex,
                  isExpanded: true,
                  dropdownColor: CrimsonColors.surface2,
                  decoration: const InputDecoration(
                    labelText: 'Kamera Seçimi',
                    isDense: true,
                    border: OutlineInputBorder(),
                  ),
                  items: camDropdownItems,
                  onChanged: (val) {
                    if (val == null) return;
                    final found = _cameras.firstWhere(
                      (c) => (c['index'] as num).toInt() == val,
                      orElse: () => {'name': 'Kamera $val'},
                    );
                    setState(() {
                      _selectedCameraIndex = val;
                      _selectedCameraName = found['name']?.toString() ?? 'Kamera $val';
                    });
                  },
                ),
              ),
              const SizedBox(width: 8),
              IconButton(
                tooltip: 'Kameraları Yenile',
                onPressed: _loadAll,
                icon: const Icon(Icons.refresh, color: CrimsonColors.cyan),
              ),
              const SizedBox(width: 8),
              FilledButton.icon(
                onPressed: _toggling ? null : _toggleRunning,
                style: FilledButton.styleFrom(
                  backgroundColor: _running ? CrimsonColors.crimson : CrimsonColors.acid,
                  foregroundColor: CrimsonColors.canvas,
                ),
                icon: Icon(_running ? Icons.stop_rounded : Icons.play_arrow_rounded),
                label: Text(_running ? 'Durdur' : 'Başlat'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildGestureRow(Map<String, dynamic> item) {
    final id = item['id']?.toString() ?? '';
    final title = item['title']?.toString() ?? id;
    final desc = item['description']?.toString() ?? '';
    final enabled = item['enabled'] == true;
    final actionType = item['action_type']?.toString() ?? 'none';
    final ctrl = _targetCtrls.putIfAbsent(id, () => TextEditingController());
    final opt = _actionOptions.firstWhere(
      (o) => o.id == actionType,
      orElse: () => _actionOptions.last,
    );
    final visual = _gestureVisuals[id] ?? const _GestureVisual('🖐️', CrimsonColors.cyan);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: CrimsonColors.surface1,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: enabled ? CrimsonColors.border : CrimsonColors.border.withValues(alpha: 0.4),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 56,
                height: 44,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: enabled
                      ? visual.accent.withValues(alpha: 0.14)
                      : CrimsonColors.surface2,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: enabled
                        ? visual.accent.withValues(alpha: 0.55)
                        : CrimsonColors.border,
                  ),
                ),
                child: Text(
                  visual.emoji,
                  style: const TextStyle(fontSize: 21),
                ),
              ),
              const SizedBox(width: 12),
              Switch(
                value: enabled,
                activeThumbColor: CrimsonColors.acid,
                onChanged: (v) => setState(() => item['enabled'] = v),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: CrimsonTextStyles.sectionTitle),
                    Text(desc, style: CrimsonTextStyles.muted),
                  ],
                ),
              ),
              OutlinedButton.icon(
                onPressed: enabled ? () => _testGesture(id) : null,
                icon: const Icon(Icons.bolt_rounded, size: 16),
                label: const Text('Test'),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              SizedBox(
                width: 240,
                child: DropdownButtonFormField<String>(
                  initialValue: _actionOptions.any((o) => o.id == actionType) ? actionType : 'none',
                  isExpanded: true,
                  dropdownColor: CrimsonColors.surface2,
                  decoration: const InputDecoration(
                    labelText: 'Yapılacak İşlem',
                    isDense: true,
                    border: OutlineInputBorder(),
                  ),
                  items: _actionOptions
                      .map((o) => DropdownMenuItem(value: o.id, child: Text(o.label)))
                      .toList(),
                  onChanged: (v) {
                    if (v != null) {
                      setState(() {
                        item['action_type'] = v;
                        if (v == 'volume_dial' &&
                            !_volumeStepPresets.any((p) => p.value == ctrl.text.trim())) {
                          ctrl.text = '4';
                        } else if (v == 'hotkey' && ctrl.text.trim().isEmpty) {
                          ctrl.text = 'media_play_pause';
                        }
                      });
                    }
                  },
                ),
              ),
              const SizedBox(width: 10),
              ..._buildTargetInputs(id, actionType, ctrl, opt),
            ],
          ),
        ],
      ),
    );
  }

  List<Widget> _buildTargetInputs(
    String id,
    String actionType,
    TextEditingController ctrl,
    _ActionOption opt,
  ) {
    if (actionType == 'hotkey') {
      final cur = ctrl.text.trim().toLowerCase();
      final matched = _hotkeyPresets.any((p) => p.value != '__custom__' && p.value == cur);
      final selectedPreset = matched ? cur : '__custom__';

      return [
        Expanded(
          flex: 3,
          child: DropdownButtonFormField<String>(
            key: ValueKey('hk_${id}_$selectedPreset'),
            initialValue: selectedPreset,
            isExpanded: true,
            dropdownColor: CrimsonColors.surface2,
            decoration: const InputDecoration(
              labelText: 'Hazır Kısayol Seç',
              isDense: true,
              border: OutlineInputBorder(),
            ),
            items: _hotkeyPresets
                .map((p) => DropdownMenuItem(value: p.value, child: Text(p.label, overflow: TextOverflow.ellipsis)))
                .toList(),
            onChanged: (v) {
              if (v == null) return;
              setState(() {
                if (v == '__custom__') {
                  if (matched) ctrl.text = '';
                } else {
                  ctrl.text = v;
                }
              });
            },
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          flex: 2,
          child: TextField(
            controller: ctrl,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(
              labelText: 'Özel Kısayol',
              hintText: 'Örn: ctrl+shift+m',
              isDense: true,
              border: OutlineInputBorder(),
            ),
          ),
        ),
      ];
    }

    if (actionType == 'volume_dial') {
      final cur = ctrl.text.trim();
      final val = _volumeStepPresets.any((p) => p.value == cur) ? cur : '4';
      return [
        Expanded(
          child: DropdownButtonFormField<String>(
            key: ValueKey('vol_${id}_$val'),
            initialValue: val,
            isExpanded: true,
            dropdownColor: CrimsonColors.surface2,
            decoration: const InputDecoration(
              labelText: 'Ses Hassasiyeti',
              isDense: true,
              border: OutlineInputBorder(),
            ),
            items: _volumeStepPresets
                .map((p) => DropdownMenuItem(value: p.value, child: Text(p.label)))
                .toList(),
            onChanged: (v) {
              if (v != null) setState(() => ctrl.text = v);
            },
          ),
        ),
      ];
    }

    return [
      Expanded(
        child: TextField(
          controller: ctrl,
          enabled: actionType != 'none' && actionType != 'mute_toggle',
          decoration: InputDecoration(
            labelText: actionType == 'play_media' ? 'MP3 / MP4 Dosya Yolu' : 'Değer / Komut',
            hintText: opt.hint,
            isDense: true,
            border: const OutlineInputBorder(),
          ),
        ),
      ),
      if (actionType == 'play_media') ...[
        const SizedBox(width: 8),
        OutlinedButton.icon(
          onPressed: () => _pickMediaFile(id),
          icon: const Icon(Icons.folder_open_outlined, size: 18),
          label: const Text('Dosya Seç'),
        ),
      ],
    ];
  }

  Widget _buildRecentEventsCard() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: CrimsonColors.surface1,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: CrimsonColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('SON TETİKLENEN HAREKETLER', style: CrimsonTextStyles.eyebrow),
          const SizedBox(height: 8),
          if (_recentEvents.isEmpty)
            const Text('Henüz tetiklenen bir el hareketi yok.', style: CrimsonTextStyles.muted)
          else
            ..._recentEvents.take(8).map((ev) {
              final ok = ev['ok'] == true;
              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(
                  children: [
                    Text(
                      '[${ev['time'] ?? ''}]',
                      style: CrimsonTextStyles.muted.copyWith(fontFeatures: CrimsonTextStyles.tabular),
                    ),
                    const SizedBox(width: 8),
                    Icon(
                      ok ? Icons.check_circle_outline : Icons.error_outline,
                      size: 15,
                      color: ok ? CrimsonColors.acid : CrimsonColors.crimson,
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        '${ev['gesture_id']} -> ${ev['detail']}',
                        style: CrimsonTextStyles.body,
                      ),
                    ),
                  ],
                ),
              );
            }),
        ],
      ),
    );
  }
}

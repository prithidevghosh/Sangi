import React, { useEffect, useRef, useState } from 'react';
import {
  Alert, AppState, Image, PermissionsAndroid, Pressable, ScrollView, StatusBar, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { requireNativeModule } from 'expo-modules-core';

const Ride = requireNativeModule('SanghiRide');
const ink = '#23365b';
const paper = '#fff4e2';

export default function App() {
  const [ride, setRide] = useState(null);
  const [invite, setInvite] = useState('');
  const [busy, setBusy] = useState(false);
  const handling = useRef(false);
  const inviteCode = invite.trim();
  const validInviteLength = inviteCode.length >= 16 && inviteCode.length <= 100;

  useEffect(() => {
    let mounted = true;
    let reading = false;
    async function refresh() {
      if (reading || AppState.currentState === 'background') return;
      reading = true;
      try {
        const snapshot = await Ride.status();
        if (mounted) setRide(snapshot);
      } finally {
        reading = false;
      }
    }
    refresh();
    const timer = setInterval(refresh, 700);
    const sub = AppState.addEventListener('change', state => { if (state === 'active') refresh(); });
    return () => { mounted = false; clearInterval(timer); sub.remove(); };
  }, []);

  async function talk() {
    if (handling.current) return;
    handling.current = true;
    setBusy(true);
    try {
      const current = await Ride.status();
      if (current.needsInvite) {
        if (!validInviteLength) return;
        await Ride.activate(inviteCode);
        setInvite('');
      } else if (current.listening) await Ride.endVoice();
      else {
        const mic = PermissionsAndroid.PERMISSIONS.RECORD_AUDIO;
        const allowed = await PermissionsAndroid.check(mic) ||
          await PermissionsAndroid.request(mic) === PermissionsAndroid.RESULTS.GRANTED;
        if (allowed) await Ride.startVoice();
        else Alert.alert('Microphone access', 'Allow microphone access in Android Settings so Sangi can hear you.');
      }
      setRide(await Ride.status());
    } catch (error) {
      Alert.alert('Sangi', error.message);
    } finally {
      handling.current = false;
      setBusy(false);
    }
  }

  const activation = ride?.needsInvite;
  const disabled = busy || !ride || (activation && !validInviteLength);
  const label = activation ? 'Activate this phone' : ride?.listening ? 'End voice session' : 'Talk to Sangi';
  const hint = activation ? 'Enter the full tester invite code you received to activate this phone.'
    : ride?.listening ? ride.caption : (ride?.detail || '');

  return (
    <SafeAreaProvider><SafeAreaView style={styles.screen}>
      <StatusBar barStyle="dark-content" backgroundColor={paper} />
      <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
        <View style={styles.bar}>
          <Text accessibilityRole="header" style={styles.wordmark}>Sangi</Text>
          <Pressable accessibilityRole="button" style={styles.settings} onPress={() => Ride.openControls(false)}>
            <Text style={styles.settingsText}>Settings</Text>
          </Pressable>
        </View>
        <View style={styles.gallery}>
          <Image source={{uri: 'sangi_radio'}} resizeMode="contain" accessible={false} style={styles.art} />
        </View>
        <View style={styles.controls}>
          {activation && <TextInput value={invite} onChangeText={setInvite} placeholder="Tester invite code"
            accessibilityLabel="Tester invite code" autoCapitalize="none" autoCorrect={false}
            secureTextEntry style={styles.input} />}
          {!!hint && <Text accessibilityLiveRegion="polite" style={styles.hint}>{hint}</Text>}
          <Pressable accessibilityLabel={label} accessibilityRole="button" accessibilityState={{disabled}}
            disabled={disabled} onPress={talk} style={({pressed}) => [styles.button, pressed && styles.pressed]}>
            <View style={[styles.disc, disabled && styles.disabled]}>
              {ride?.listening ? <View style={styles.stop} /> : <View style={styles.mic}>
                <View style={styles.capsule} /><View style={styles.cradle} /><View style={styles.stem} /><View style={styles.foot} />
              </View>}
            </View>
            <Text style={styles.action}>{label}</Text>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView></SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: paper },
  page: { flexGrow: 1, paddingHorizontal: 24, paddingTop: 10, paddingBottom: 34 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  wordmark: { fontFamily: 'SanghiSerif', color: ink, fontSize: 44 },
  settings: { minHeight: 48, justifyContent: 'center', paddingHorizontal: 8 },
  settingsText: { color: ink, fontSize: 17 },
  gallery: { flex: 1, minHeight: 230, justifyContent: 'center', alignItems: 'center' },
  art: { width: '100%', maxWidth: 460, aspectRatio: 1 },
  controls: { alignItems: 'center', gap: 12 },
  input: { width: '100%', borderWidth: 1, borderRadius: 12, borderColor: ink, color: ink, fontSize: 18, paddingHorizontal: 16 },
  hint: { color: ink, textAlign: 'center', fontSize: 18 },
  button: { alignItems: 'center', gap: 10, paddingHorizontal: 20 },
  disc: { width: 88, height: 88, borderRadius: 44, backgroundColor: ink, alignItems: 'center', justifyContent: 'center' },
  action: { color: ink, fontSize: 20, fontWeight: '600' },
  pressed: { opacity: 0.76 },
  disabled: { backgroundColor: '#687386' },
  stop: { backgroundColor: paper, width: 26, height: 26, borderRadius: 5 },
  mic: { width: 36, height: 44, alignItems: 'center' },
  capsule: { position: 'absolute', top: 1, width: 15, height: 25, borderRadius: 8, backgroundColor: paper },
  cradle: { position: 'absolute', top: 16, width: 29, height: 17, borderBottomLeftRadius: 15,
    borderBottomRightRadius: 15, borderColor: paper, borderWidth: 3, borderTopWidth: 0 },
  stem: { position: 'absolute', top: 32, width: 3, height: 8, backgroundColor: paper },
  foot: { position: 'absolute', top: 39, width: 16, height: 3, borderRadius: 2, backgroundColor: paper },
});

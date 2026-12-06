import React, { useEffect, useRef, useState } from 'react';
import {
  AccessibilityInfo, Alert, Animated, AppState, Image, PermissionsAndroid, Pressable, ScrollView,
  StatusBar, StyleSheet, Text, TextInput, useWindowDimensions, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { requireNativeModule } from 'expo-modules-core';
import SettingsScreen from './SettingsScreen';

const Ride = requireNativeModule('SanghiRide');
const ink = '#1e3251';
const apricot = '#fde2c2';
const ivory = '#fff9ef';

function DialSymbol({active}) {
  if (active) return <View style={styles.stopMark} />;
  return <View style={styles.micMark}>
    <View style={styles.micBody}>
      <View style={styles.micCut} /><View style={styles.micCut} />
    </View>
    <View style={styles.micYoke} /><View style={styles.micStem} /><View style={styles.micFoot} />
  </View>;
}

function VoiceDial({active, disabled, label, onPress, detail}) {
  const pulse = useRef(new Animated.Value(0)).current;
  const [reduceMotion, setReduceMotion] = useState(true);
  useEffect(() => {
    let mounted = true;
    AccessibilityInfo.isReduceMotionEnabled().then(value => { if (mounted) setReduceMotion(value); });
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    return () => { mounted = false; sub.remove(); };
  }, []);
  useEffect(() => {
    if (!active || reduceMotion) return;
    const animation = Animated.sequence([
      Animated.timing(pulse, {toValue: 1, duration: 1150, useNativeDriver: true}),
      Animated.timing(pulse, {toValue: 0, duration: 1150, useNativeDriver: true}),
    ]);
    animation.start();
    return () => { animation.stop(); pulse.setValue(0); };
  }, [active, reduceMotion, pulse]);
  return <>
    <Pressable accessibilityRole="button" accessibilityLabel={label}
      accessibilityState={{disabled}} disabled={disabled} onPress={onPress}
      style={styles.dialButton}>
      {({pressed}) => <>
        <View style={styles.dialRow}>
          <View style={[styles.touch, pressed && styles.depressed, disabled && styles.disabled]}>
            {active && <Animated.View pointerEvents="none" style={[styles.halo, {
              opacity: pulse.interpolate({inputRange: [0, 1], outputRange: [0.36, 0.1]}),
              transform: [{scale: pulse.interpolate({inputRange: [0, 1], outputRange: [1, 1.12]})}],
            }]} />}
            <Image accessible={false} resizeMode="contain" style={styles.dial}
              source={require('./assets/voice-dial.png')} />
            <DialSymbol active={active} />
          </View>
        </View>
        <Text style={[styles.action, styles.dialLabel]}>{label}</Text>
      </>}
    </Pressable>
    <Text accessibilityLiveRegion="polite" style={styles.hint}>{detail}</Text>
  </>;
}

export default function App() {
  const {width, height} = useWindowDimensions();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const returnHome = React.useCallback(() => setSettingsOpen(false), []);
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
  const label = activation ? 'Activate this phone' : ride?.listening ? 'End conversation' : 'Talk to Sangi';
  let detail = ride?.detail || 'Tap the mic and speak in your language.';
  if (ride?.listening) {
    detail = ride.caption?.startsWith('Listening') ? 'Listening. Go ahead.' : ride.caption;
  }
  const artSize = Math.min(width - 48, height * (activation ? .29 : .36), 340);
  if (settingsOpen) return <SafeAreaProvider><SettingsScreen ride={ride} api={Ride} onBack={returnHome} /></SafeAreaProvider>;
  return (
    <SafeAreaProvider><SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <StatusBar barStyle="dark-content" backgroundColor={apricot} />
      <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
        <View style={styles.bar}>
          <Text accessibilityRole="header" style={styles.wordmark}>Sangi</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Settings"
            onPress={() => setSettingsOpen(true)}
            style={({pressed}) => [styles.settings, pressed && styles.settingsPressed]}>
            <View style={styles.sliders} importantForAccessibility="no-hide-descendants">
              {[2, 9].map(left => <View key={left} style={styles.slider}>
                <View style={[styles.knob, {left}]} />
              </View>)}
            </View>
            <Text style={styles.settingsText}>Settings</Text>
          </Pressable>
        </View>
        <View style={styles.gallery}>
          <View style={{width: artSize, height: artSize}} importantForAccessibility="no-hide-descendants">
            <Image source={{uri: 'sangi_radio'}} resizeMode="contain" style={styles.art} />
            <Image source={{uri: 'sangi_paper_edge'}} resizeMode="stretch" style={styles.art} />
          </View>
        </View>
        <SafeAreaView edges={['bottom']} style={styles.panel}>
          {activation ? <View style={styles.activation}>
            <Text style={styles.action}>Activate this phone</Text>
            <Text style={styles.hint}>Enter your tester invite code to start talking.</Text>
            <TextInput value={invite} onChangeText={setInvite} placeholder="Tester invite code"
              placeholderTextColor="#716b63" accessibilityLabel="Tester invite code"
              autoCapitalize="none" autoCorrect={false} secureTextEntry style={styles.input} />
            <Pressable accessibilityRole="button" accessibilityLabel="Activate this phone"
              accessibilityState={{disabled}} disabled={disabled} onPress={talk}
              style={({pressed}) => [styles.activateButton, disabled && styles.disabled, pressed && styles.settingsPressed]}>
              <Text style={styles.activateText}>Activate this phone</Text>
            </Pressable>
          </View> : <VoiceDial label={label} active={!!ride?.listening} onPress={talk}
              disabled={disabled} detail={detail} />}
          {Ride.openCallCheck && <Pressable accessibilityRole="button" onPress={() => Ride.openCallCheck().catch(() =>
            Alert.alert('Call protection', 'Couldn’t open the call check. Please try again.'))}
            style={styles.callCheck}><Text style={styles.settingsText}>Check this call</Text></Pressable>}
        </SafeAreaView>
      </ScrollView>
    </SafeAreaView></SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  screen: {flex: 1, backgroundColor: apricot},
  page: {flexGrow: 1, backgroundColor: apricot},
  bar: {paddingHorizontal: 24, paddingTop: 10, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center'},
  wordmark: {fontFamily: 'SanghiSerif', fontSize: 53, letterSpacing: -1.8, includeFontPadding: false, color: ink},
  settings: {minHeight: 48, paddingHorizontal: 15, gap: 9, borderRadius: 24, borderWidth: 1,
    borderColor: '#ccad8a', flexDirection: 'row', alignItems: 'center', justifyContent: 'center'},
  settingsPressed: {opacity: .74},
  settingsText: {fontSize: 16, color: ink, fontWeight: '500'},
  sliders: {width: 16, gap: 5},
  slider: {height: 1.5, backgroundColor: ink, borderRadius: 2},
  knob: {position: 'absolute', top: -1.5, width: 5, height: 5, borderRadius: 3, backgroundColor: ink},
  gallery: {flexGrow: 1, alignItems: 'center', justifyContent: 'center', paddingVertical: 12},
  panel: {backgroundColor: ivory, borderTopLeftRadius: 36, borderTopRightRadius: 36,
    borderColor: '#e7ceac', borderTopWidth: 1, alignItems: 'center', paddingHorizontal: 20,
    paddingTop: 24, paddingBottom: 26},
  callCheck: {minHeight: 48, marginTop: 6, justifyContent: 'center', paddingHorizontal: 18},
  art: {position: 'absolute', width: '100%', height: '100%'},
  dialButton: {width: '100%', alignItems: 'center'},
  dialRow: {width: '100%', maxWidth: 350, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-evenly'},
  touch: {width: 118, height: 118, borderRadius: 60, alignItems: 'center', justifyContent: 'center'},
  depressed: {transform: [{translateY: 3}, {scale: .95}]},
  disabled: {opacity: .47},
  dial: {width: '100%', height: '100%'},
  micMark: {position: 'absolute', width: 40, height: 49, top: 26},
  micBody: {position: 'absolute', top: 1, left: 12, width: 17, height: 29, borderRadius: 9,
    backgroundColor: '#ffebc6', paddingTop: 9, gap: 3},
  micCut: {width: 6, height: 2, backgroundColor: '#273679', borderRadius: 2},
  micYoke: {position: 'absolute', left: 6, top: 18, width: 29, height: 20,
    borderBottomLeftRadius: 16, borderBottomRightRadius: 16, borderLeftWidth: 3.6,
    borderRightWidth: 3.6, borderBottomWidth: 3.6, borderColor: '#ffebc6'},
  micStem: {position: 'absolute', left: 18.5, top: 35, width: 4, height: 9, backgroundColor: '#ffebc6'},
  micFoot: {position: 'absolute', left: 12, top: 43, width: 17, height: 3.5, borderRadius: 2, backgroundColor: '#ffebc6'},
  stopMark: {position: 'absolute', top: 40, width: 27, height: 27, borderRadius: 5, backgroundColor: '#ffebc6'},
  halo: {position: 'absolute', width: '99%', height: '99%', top: '0%', borderWidth: 3, borderRadius: 100, borderColor: '#c98723'},
  action: {fontFamily: 'SanghiSerif', fontSize: 39, letterSpacing: -.85,
    includeFontPadding: false, color: ink, textAlign: 'center'},
  dialLabel: {marginTop: 8},
  hint: {fontSize: 17, lineHeight: 25, color: '#4c5661', textAlign: 'center', marginTop: 5, maxWidth: 420},
  activation: {width: '100%', maxWidth: 400, alignItems: 'center'},
  input: {alignSelf: 'stretch', minHeight: 54, fontSize: 17, color: ink, backgroundColor: '#fffdf8',
    borderColor: '#978c7d', borderWidth: 1, borderRadius: 14, paddingHorizontal: 15, marginTop: 18},
  activateButton: {alignSelf: 'stretch', minHeight: 54, borderRadius: 18, alignItems: 'center',
    justifyContent: 'center', marginTop: 12, backgroundColor: ink},
  activateText: {fontSize: 17, fontWeight: '600', color: ivory},
});
